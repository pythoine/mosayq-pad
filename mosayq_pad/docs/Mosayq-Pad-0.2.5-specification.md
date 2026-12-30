# Mosayq Pad 0.2.5 — Interface consolidation

30 December 2026. Parent: issued 0.2.4 source archive, SHA-256 e133318abfd4c109fd3514413bd2b4f57678c808bfe81b1693261a7177b87414.

## Purpose

Reduce control density while retaining the fast, offline note-taking workflow. This is a presentation and command-organisation iteration, not a new editor, data migration or feature expansion.

## Main window

- Retain actual app logo, native Qt window/menu/widget presentation, and coloured note cards.
- Global header: app identity, flexible search, New note and New checklist. Sort, grouping, colour filtering and list/grid modes move next to the note browser.
- Browser: category title and count; compact Colour, Sort and View buttons; active grouping, reversal and within-colour sorting status where applicable. Search result type appears during search. Calendar retains its dedicated agenda and suppresses irrelevant display controls.
- Sidebar: collapsible Notes, Planning, Folders, Tags (when present) and Storage sections. Separate label/count geometry, group indentation, native disclosure arrows, persisted expansion preferences. Explicit category navigation expands its destination; hidden/collapsed categories remain reachable through Navigate and eligible keyboard cycling. No folder or note data changes.
- Selected note: compact status/actions, complete/incomplete, pin, reader/edit controls and More. Planning and scheduling controls remain directly accessible; less frequent actions collected in context-dependent grouped menus.
- Checklist: progress, editing controls and Checklist actions (order, hide completed, check/uncheck, item operations, undo/redo as applicable); display preferences remain accessible when a checklist is in Trash.
- Multiple selection: count and compact Move, Colour, Complete/Incomplete, Archive/Restore and Trash/Restore buttons plus More. Commands share the same actions and validation used by the menu bar.

## Menu structure

| Menu | Contents |
| --- | --- |
| File | New note/checklist, Save, Import, Export, Backup, data folder, Quit |
| Edit | Undo/Redo, Find in Note and matches, Colour Management, Settings |
| Note | Edit, completion, pin, duplicate, Organise, Planning, Calendar, Reminder, archive/trash/restore and permanent deletion where appropriate |
| Folder | Folder creation/rename/removal, groups and folder icon |
| Navigate | History, Search, Search History, Search Match, Links in Note, previous/next category and grouped categories |
| View | Display Mode, Sort By, Group By, Within Colour when relevant, Colour Filter, Reverse Order, layout, sidebar and expanded sections, open mode, colour counts |
| Help | Documentation, keyboard shortcuts, About |

The note More and right-click menus and bulk surfaces reuse commands rather than duplicate implementations. Existing shortcuts, native AppMenu and both pane layouts remain. No alterations to note/checklist storage, SQLite schema 11, link resolution, backup policy, recurrence engines, export formats, dependencies or extension classification. Root README current-release marker updated only.

## Acceptance

Six additional GUI tests cover menu inventory and unique shortcuts, compact geometry, collapse persistence and keyboard navigation, native menu choices and calendar transitions, single/bulk command reuse, and checklist preferences. Existing tests retain the original functional assertions; five test files update references to moved controls/menu paths or revised labels. Both Qt binding suites are required on the packaged extraction; native KDE/Wayland and Windows testing remain distinct.
