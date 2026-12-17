-- The name of the channel or thread a search picked in a place, as Discord gave it, and why
-- the last alert could not be posted there (it went to the place's main channel instead).
-- Empty when the name isn't known, and when nothing is wrong.
ALTER TABLE query_destinations ADD COLUMN thread_name TEXT;
ALTER TABLE query_destinations ADD COLUMN thread_problem TEXT;
