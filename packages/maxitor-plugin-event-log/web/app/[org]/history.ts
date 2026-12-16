import type { PageHistory } from "@maxitor/panel";

export const JOURNAL_HISTORY: PageHistory = {
  "bars": "event_log_bars",
  "milestones": "list_event_milestones",
  "card": "event_milestone_card",
  "kinds": {
    "core_event": {"tone":"blue","look":"filled","lead":"solid","term":"Core event","def":"An organization event recorded by the core."},
    "plugin_event": {"tone":"purple","look":"filled","lead":"solid","term":"Plugin event","def":"An organization event recorded by an enabled plugin."}
  }
};
