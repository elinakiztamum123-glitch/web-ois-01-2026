"""Уведомления об изменениях числа мест и статуса."""
from alembic import op

revision = "6f881ca33008"
down_revision = "8a54e1107c21"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE FUNCTION broadcast_seats(eid bigint) RETURNS void LANGUAGE plpgsql AS $$
        DECLARE e events%ROWTYPE;
                free integer := 0;
        BEGIN
            SELECT * INTO e FROM events WHERE id = eid FOR NO KEY UPDATE;
            IF NOT FOUND THEN RETURN; END IF;
            IF e.status = 'published' THEN
                SELECT e.capacity - count(*) INTO free FROM registrations
                WHERE event_id = eid AND status = 'active';
            END IF;
            PERFORM pg_notify('seats', json_build_object('event_id', eid,
                'free_seats', free, 'status', e.status, 'capacity', e.capacity)::text);
        END $$;
    """)
    op.execute("""
        CREATE FUNCTION changed_seats() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            IF TG_TABLE_NAME = 'events' THEN
                PERFORM broadcast_seats(NEW.id);
            ELSE
                IF TG_OP <> 'INSERT' THEN
                    IF TG_OP = 'DELETE' OR OLD.event_id IS DISTINCT FROM NEW.event_id THEN
                        PERFORM broadcast_seats(OLD.event_id);
                    END IF;
                END IF;
                IF TG_OP <> 'DELETE' THEN PERFORM broadcast_seats(NEW.event_id); END IF;
            END IF;
            RETURN NULL;
        END $$;
    """)
    op.execute("""
        CREATE TRIGGER event_seats AFTER INSERT OR UPDATE OF capacity, status ON events
        FOR EACH ROW EXECUTE FUNCTION changed_seats()
    """)
    op.execute("""
        CREATE TRIGGER registration_seats AFTER INSERT OR DELETE OR UPDATE OF event_id, status
        ON registrations FOR EACH ROW EXECUTE FUNCTION changed_seats()
    """)


def downgrade() -> None:
    op.execute("DROP TRIGGER registration_seats ON registrations")
    op.execute("DROP TRIGGER event_seats ON events")
    op.execute("DROP FUNCTION changed_seats()")
    op.execute("DROP FUNCTION broadcast_seats(bigint)")
