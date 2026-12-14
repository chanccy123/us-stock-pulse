from datetime import timedelta
import pandas as pd
import exchange_calendars as xc

def completed_sessions(now=None, days=1100):
    """XNYS sessions through last close + 60 minutes; UTC clock handles DST."""
    now = pd.Timestamp.now(tz='UTC') if now is None else pd.Timestamp(now)
    if now.tzinfo is None:
        raise ValueError('now must be timezone-aware')
    now = now.tz_convert('UTC')
    end = pd.Timestamp(now.tz_convert('America/New_York').date())
    start = end - pd.Timedelta(days=days)
    cal = xc.get_calendar('XNYS', start=start - pd.Timedelta(days=7), end=end + pd.Timedelta(days=7))
    sessions = cal.sessions_in_range(start, end)
    while len(sessions) and cal.session_close(sessions[-1]) + pd.Timedelta(hours=1) > now:
        sessions = sessions[:-1]
    if len(sessions)==0: raise RuntimeError('No completed exchange session')
    return pd.DatetimeIndex(sessions).tz_localize(None).normalize()
