from sqlalchemy import text
from sqlalchemy.orm import Session

# One atomic statement: start a window, or count within the current one.
# clock_timestamp() is used (not now()) so the window moves on inside long transactions.
_HIT = text(
    """
    INSERT INTO rate_limits AS r (key, window_start, count)
    VALUES (:key, clock_timestamp(), 1)
    ON CONFLICT (key) DO UPDATE SET
        count = CASE
            WHEN r.window_start <= clock_timestamp() - make_interval(secs => :window)
            THEN 1 ELSE r.count + 1 END,
        window_start = CASE
            WHEN r.window_start <= clock_timestamp() - make_interval(secs => :window)
            THEN clock_timestamp() ELSE r.window_start END
    RETURNING
        count AS attempts,
        CEIL(EXTRACT(EPOCH FROM (
            window_start + make_interval(secs => :window) - clock_timestamp()
        )))::int AS retry_after
    """
)


def hit(session: Session, key: str, window_seconds: int) -> tuple[int, int]:
    """Count one attempt. Returns (attempts in this window, seconds until it resets)."""
    row = session.execute(_HIT, {"key": key, "window": window_seconds}).one()
    return int(row.attempts), max(1, int(row.retry_after))
