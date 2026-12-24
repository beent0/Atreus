# Write task fields in brackets, not emoji

A task line holds its fields as `[due:: …]`, `[priority:: …]`, `[deadline:: …]`, `[repeat:: …]` and `[completion:: …]`. Atreus no longer reads emoji, so one in a title stays in the title (#94). Typing follows Todoist, which uses none; Todoist has no file format to copy, and these are the inline fields Obsidian's Dataview reads.

Reading emoji only at the end of a line was tried and reverted: existing lines lost their dates. Keeping both forms would have left typed emoji read as fields.

Older lines are converted once, after a backup. Going back to an older version and upgrading again converts them again, which a record that travels with the notes makes possible. Where an older version edited converted notes, an emoji may be a field or typed text; the app asks rather than guess (#219). This is hard to undo: an Obsidian plugin that expects the emoji form of the Tasks plugin no longer sees the dates and priorities.
