-- Automatic builds without polling (builds/auto.py): whenever a change marks a project pending
-- (`autobuild_since` set, by `sources_changed` or a stale-project request), `NOTIFY autobuild`
-- wakes the worker's builders at once. An urgent change (upload, diagram export, paste) is due at
-- once (`autobuild_since = '-infinity'`); typing still waits for its quiet period. The claim, which
-- clears `autobuild_since`, notifies nobody. Identical notifications of one transaction fold into one.

CREATE FUNCTION projects_autobuild_notify() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    PERFORM pg_notify('autobuild', '');
    RETURN NULL;
END
$$;

CREATE TRIGGER projects_autobuild_notify
    AFTER UPDATE OF autobuild_since, sources_changed_at ON projects
    FOR EACH ROW WHEN (NEW.autobuild_since IS NOT NULL)
    EXECUTE FUNCTION projects_autobuild_notify();
