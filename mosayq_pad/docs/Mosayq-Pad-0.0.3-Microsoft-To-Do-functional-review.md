# Mosayq Pad — Microsoft To Do secondary functional reference
27 December 2026 | Read-only research, no source implementation or release

## Input and evidentiary limits
- Supplied Microsoft_To_Do__Lists_&_Tasks_2.143.8740.02.beta_APKPure.apk, 29,195,651 bytes, SHA-256 0714fd28a0996d54d3d5827a8394a8379961bd3ef3affc04075802104a400352.
- Manifest package com.microsoft.todos, version 2.143.8740.02.beta, version code 8742, SDK min 26/target 34/compile 34. ZIP CRC clean, three DEX header SHA-1 and Adler-32 checks pass. Official signature provenance not independently established. Beta build, flags/entitlement may vary.
- 1,820 ZIP entries, 24,048 DEX class definitions including libraries, 1,670 simple string IDs, 390 layout and 16 menu resource IDs. Scanned 124,703 DEX method bodies, no truncated/unknown instruction encountered in local scanner.
- Static manifest, resource labels, menu XML and selected literal references in code, not installed, executed, signed in or tested. No proprietary interface, assets, program code, tokens or remote service interactions reproduced. Code references strengthen evidence of feature presence but not proof of behavior, reachability, correctness or offline capability.
- Compare to existing independent Mosayq Pad 0.0.3 and proposed 0.0.4 spec. Source manifest still verifies. The approved direction is exclusively offline and the 0.0.4 scope is unchanged.

## Strongest useful ideas
| Capability observed in APK | Evidence | Independent Mosayq adaptation |
|---|---|---|
| Smart collections: All, My Day, Important, Planned, Completed, Tasks | String resources referenced in decoded methods; settings for hiding empty smart lists | Local virtual queries: All notes, Today, Planned, Important, Completed, Overdue, Reminders. Reuse same note IDs, not copies. Automatically hide empty optional collections if user selects. List/collection counts stay consistent. Flagged emails and Assigned to me excluded |
| My Day/manual daily planning and show due-today tasks | Resource labels and My Day layout, smart-list references; automatic due-today toggle declaration | Date-specific selected task/note set, optional due-today inclusion, never change original due date. Day rollover and unfinished carryover policy need separate decision |
| Distinct due date and reminder | Separate task due-date/notification/repeat menus and code references | Independently model assigned/planned date, due date, reminder and completion. Existing created/modified preserved. Not full task system in 0.0.4 |
| Checklist progress | Code reference to incomplete steps metadata; completion labels | Completed/total, preserve whole-note status independently. Already partial in 0.0.3; improve visibility without changing 0.0.4 scope |
| Promote a step to a task | Step menu, resource literal reference in method body | Optional explicit “Promote to note/checklist” action, preserve text, offer to keep or replace source item; transaction, avoid duplicate/lost work, optional backlink when links arrive |
| Completed visibility | Show/hide completed tasks and items, code references | Optional hide completed checklist entries while full data stays available, count shows true total; add Completed smart collection when whole-note completion exists |
| Duplicate list completion policy | Duplicate dialog asks whether completed tasks and steps should remain complete; references in code | For copied checklist: explicit retain/reset checked item option; never change original. Whole-note status and dates/reminders need agreed policy |
| Sort/group | Alphabetical, completed, created, due, importance, My Day addition; reverse sort code reference; grouping by due date/list/category labels | Later sort/group by real fields after state model introduced; reverse only by explicit user action, preserve manual order. Do not add unimplemented sorts in 0.0.4 |
| Batch actions | Menu contains Add to My Day, reschedule/no due date/today/tomorrow/next week/pick date, select all, importance, move, copy, delete | Supports more sophisticated later batch operations. Keep 0.0.4 operations as specified; gated by date/importance/folder support |
| Custom repetition | Custom interval and type dialog resources referenced in methods | General “every N days/weeks/months/years” independent design plus weekday combinations where specified, alongside confirmed ColorNote recurrence variants; test DST and monthly edges. Specific selectable units and next-occurrence policy not fully exercised |
| Snooze | Snooze label and bottom-sheet layout referenced in method | Explicit postpone notification without moving planned/due dates or completing note; define local scheduler and snooze intervals later |
| Pinned notifications | Reminder setting text explains pin until view/complete/snooze | Optional tray/persistent notification, separate from pinning note in browser. Respect desktop platform policy; do not promise notification persistence when app quits |
| Due Today notification | Notification time/toggle resource | Optional local daily summary at configured local time, only when notifications are enabled and background behavior qualified |
| List groups/folders | Group creation label referenced in code, add/remove lists, rename/ungroup menu | Optional local collections grouped into folders; ungroup/move need clear non-destructive semantics. Keep tags and colours; do not imitate MS layout |
| Search result types | Separate note, step and title result layouts referenced in methods | Current search covers title/content/checklist; later show match type/line/item and navigate precisely |
| Task notes/file metadata | Note/add file labels and file search layouts | Current text + checklist types sufficient. Do not introduce attachments or combined task bodies in 0.0.4; separate local-only design later if desired |
| Send/print/list duplication | Compiled list view menu | Local copy/export/print eventually, existing Mosayq export protected. Not new 0.0.4 scope |

## Recommended architecture
- Keep primary identities Text note / Checklist. Do not split into a new Tasks app or add a full task-specific object type without agreement; richer optional scheduling/completion metadata can serve both.
- Pin order and importance are different: pinned means always at top of browser, important means priority. If adding importance later, define separate optional marker, not replacement for user's existing pin.
- Assigned/planned date (chosen day for work), due date (deadline), reminder instant/date, occurrence state, completion date, created and modified timestamps are distinct. Data-only date values must not be stored as UTC midnight; explicit timezone semantics for notifications. Use stable UUID and backward-compatible migrations.
- Today can optionally include due items and manually planned items without changing dates or making new records. Completed excludes unfinished tasks; Overdue derives from elapsed due dates plus incomplete state by defined local-day policy. Planned groups can show no-date/today/tomorrow/future as appropriate. Set policy for archive/trash/locked notes and show/hide counts.
- Promotion must be transactional; if user cancels, no changes. Consider preserve original source as link rather than automatically remove. Whole-note check and checklist progress separate.
- Checklist duplicate policy should be discoverable and non-destructive; current duplicate already clones checked steps and clears reminder/unpins. Do not alter baseline policy silently.
- Explicit snooze modifies notification occurrence, not date or completion state. Recurrence requires independent engineering and tests; avoid making alarms require network or an account.

## Delivery and roadmap
The existing 0.0.4 spec is unchanged (four modes, counts, sort, contextual multiselect and batches). Added research should shape future specifications only:
- 0.0.5: checklist promote-to-note concept if approved, show/hide completed, completion-aware duplicate, checklist progress and completion/undo policy; potentially Completed smart collection after real completion field.
- 0.0.6: preferences and link navigation, optional matching-result context/filter refinements.
- 0.0.7: calendar, separate planned and due dates, Today/Planned/Overdue queries, collection auto-hide and importance only by explicit scope decision.
- 0.0.8: custom interval recurrence, snooze, local notification timing, task scheduling and reminder recovery, optional pinned local notifications. Individually test before claiming reliability.
- Later: folders/groups, local attachments, native printing if authorized. No network features in this programme.

## Explicit exclusions
No Microsoft account/sign-in, Outlook/flagged mail, Teams/Planner, cloud lists/collaboration, invitations, assignment to other users, telemetry, feedback network, cloud suggestions, AI, remote sync, remote files or account-dependent widgets. No visual imitation, proprietary code, resources or music. Similar user-facing functions will be independently implemented in Mosayq's existing desktop architecture.

## Conclusion
ColorNote remains the primary reference for colour-organized notes and checklists. Microsoft To Do adds the most value to future task-oriented aspects: smart collections, carefully separated scheduling metadata, checklist completion/promotion/duplication behavior and notification snooze. It is not a replacement for ColorNote and does not warrant changing the 0.0.4 scope. This report is additional research for the internal docs folder, not a source release.
