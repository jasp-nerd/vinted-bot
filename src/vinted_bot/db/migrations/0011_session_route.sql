-- Which way out a stored session's cookie was minted through, so a restart replays it the
-- same way instead of going direct with a cookie a proxy obtained. A fingerprint of the
-- proxy, never its address: a proxy URL often carries a password. 'direct' for none;
-- NULL for a session stored before this column, whose route nobody knows.
ALTER TABLE sessions ADD COLUMN route TEXT;
