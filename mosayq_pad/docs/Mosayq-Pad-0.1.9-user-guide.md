# Navigation and search — Mosayq Pad 0.1.9

Extract the new source into a separate application directory and run main.py as usual. Use the existing profile; there is no migration, password feature, new dependency or need to delete any data. The 0.1.8 backup correction is unchanged and the user confirmed it works on their installation.

## Desktop navigation

- Ctrl+L switches between side-by-side and stacked content panes.
- Ctrl+Tab and Ctrl+Shift+Tab navigate forward and backward through the existing category sidebar, wrapping at the ends. They skip headings and include folders and tags. Ctrl+arrow text editing retains its ordinary meaning.
- F9 hides or shows the category sidebar. Shift+F9 changes its position (left/right), even when hidden.
- View → Categories, Layout and Category Sidebar expose these controls in the native app menu. The same category navigation works with the sidebar hidden. Note → Empty Trash… uses the original recovery-point and confirmation guards.
- Settings → Appearance and presentation → Startup screen chooses All notes or Calendar for the next launch. Existing profiles default to All notes. Sidebar visibility, side and previous width persist separately from the content layout.

## Search

Use Ctrl+F and type as before: each whitespace-separated term must match somewhere in the note's existing indexed fields; case-insensitive literal matching, not fuzzy matching, regex, or quoted phrases. Results still follow the selected collection, sort and colour. While searching, the new selector provides All matches, Title, Text, Checklist items and Tags; counts overlap, so don't add them together. Calendar type counts reflect the selected day and markers reflect the chosen group. Clearing or submitting a new search resets the type to All matches. Cards show nearby highlighted excerpts, including checked items and title/tag-only hits; hover for the full match-type summary. Compact List shows a shorter excerpt.

Open a single result to reveal its first match using your normal Reader/Edit preference. Note → Go to Search Match… or the result's context menu opens a chooser with individual matching locations; use Previous/Next for further pages. A checked item can temporarily be shown if completed items are normally hidden. Clearing search restores the ordinary hidden-item policy. Search navigation does not rewrite a note or change its timestamps. In-note Find (Ctrl+Shift+F, F3, Shift+F3) remains a separate workflow and its entered term/case setting are not overwritten by global search.

## Acceptance

This source is qualified in the available Linux offscreen Qt 5 environment. Fresh Qt 6 and native Fedora KDE/Wayland, global-menu and Windows acceptance remain outstanding. No change to system-owned theme or AppMenu export behavior was made.
