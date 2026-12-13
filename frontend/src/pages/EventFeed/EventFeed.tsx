import { useState, useEffect, type FormEvent } from 'react';
import { Link } from 'react-router-dom';
import { eventService } from '../../services/events';
import type { Event } from '../../types/event';
import Footer from '../../components/Footer/Footer';
import Watermark from '../../components/Watermark/Watermark';
import styles from './EventFeed.module.css';

const SPORTS = [
  'Football', 'Basketball', 'Tennis', 'Volleyball', 'Badminton',
  'Table Tennis', 'Running', 'Cycling', 'Swimming', 'Hiking',
  'Cricket', 'Baseball', 'Rugby', 'Hockey', 'Golf', 'Handball',
  'Futsal', 'Squash', 'Boxing', 'Gym / Workout', 'Yoga', 'Other',
];

function formatDate(iso: string) {
  return new Date(iso).toLocaleDateString('en-US', {
    weekday: 'short',
    month: 'short',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  });
}

export function EventFeedPage() {
  const [events, setEvents] = useState<Event[]>([]);
  const [loading, setLoading] = useState(true);
  const [showAll, setShowAll] = useState(true);
  const [sport, setSport] = useState('');
  const [location, setLocation] = useState('');
  const [from, setFrom] = useState('');
  const [to, setTo] = useState('');
  const [recommendedSport, setRecommendedSport] = useState<string | null>(null);

  const notFull = (e: Event) =>
    e.confirmed_count === undefined || e.confirmed_count < e.max_players;

  const fetchRecommended = async () => {
    setLoading(true);
    try {
      const res = await eventService.getRecommendedEvents();
      setRecommendedSport(res.meta.favourite_sport);
      setEvents(res.data.filter(notFull));
    } catch {
      setEvents([]);
    } finally {
      setLoading(false);
    }
  };

  const fetchAll = async (filters?: { sport?: string; location?: string; from?: string; to?: string }) => {
    setLoading(true);
    try {
      const res = await eventService.listPublicEvents(filters);
      setEvents(res.data.filter(notFull));
    } catch {
      setEvents([]);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (showAll) {
      fetchAll();
    } else {
      fetchRecommended();
    }
  }, [showAll]);

  const handleFilter = (e: FormEvent) => {
    e.preventDefault();
    fetchAll({
      sport: sport || undefined,
      location: location || undefined,
      // Both dates are inclusive, in local time.
      from: from ? new Date(`${from}T00:00:00`).toISOString() : undefined,
      to: to ? new Date(`${to}T23:59:59.999`).toISOString() : undefined,
    });
  };

  return (
    <div className={styles.page}>
      <Watermark />
      <div className={styles.container}>
        <div className={styles.header}>
          <h1 className={styles.title}>Find a Game</h1>
          <p className={styles.subtitle}>Browse open events and join the action</p>
        </div>

        <div className={styles.modeRow}>
          <button
            type="button"
            className={`${styles.modeBtn} ${showAll ? styles.modeBtnActive : ''}`}
            onClick={() => setShowAll(true)}
          >
            All Events
          </button>
          <button
            type="button"
            className={`${styles.modeBtn} ${!showAll ? styles.modeBtnActive : ''}`}
            onClick={() => setShowAll(false)}
          >
            Recommended
          </button>
        </div>

        {showAll && (
          <form className={styles.filters} onSubmit={handleFilter}>
            <select
              value={sport}
              onChange={(e) => setSport(e.target.value)}
              className={styles.filterInput}
            >
              <option value="">All sports</option>
              {SPORTS.map((s) => (
                <option key={s} value={s}>{s}</option>
              ))}
            </select>
            <input
              type="text"
              placeholder="Filter by location…"
              value={location}
              onChange={(e) => setLocation(e.target.value)}
              className={styles.filterInput}
            />
            <input
              type="date"
              value={from}
              onChange={(e) => setFrom(e.target.value)}
              className={styles.filterInput}
            />
            <input
              type="date"
              value={to}
              onChange={(e) => setTo(e.target.value)}
              className={styles.filterInput}
            />
            <button type="submit" className={styles.filterBtn}>
              Search
            </button>
          </form>
        )}

        {!showAll && recommendedSport && (
          <div className={styles.recommendedNote}>
            Showing events for your favourite sport: <strong>{recommendedSport}</strong>
          </div>
        )}

        {loading ? (
          <div className={styles.loading}>Loading events…</div>
        ) : events.length === 0 ? (
          <div className={styles.emptyState}>
            No events found. Try adjusting your filters or create a new event!
          </div>
        ) : (
          <div className={styles.grid}>
            {events.map((event) => (
              <Link
                key={event.id}
                to={`/events/${event.id}`}
                className={styles.card}
              >
                <span className={styles.cardSport}>{event.sport}</span>
                <span className={styles.cardTitle}>{event.location}</span>
                <div className={styles.cardMeta}>
                  <span className={styles.cardMetaRow}>
                    Start: {formatDate(event.start_time)}
                  </span>
                  <span className={styles.cardMetaRow}>
                    End: {formatDate(event.end_time)}
                  </span>
                </div>
                <div className={styles.cardFooter}>
                  <span className={styles.cardPlayers}>
                    {event.confirmed_count !== undefined
                      ? `${event.confirmed_count} / ${event.max_players} players`
                      : `Max ${event.max_players} players`}
                  </span>
                  <span
                    className={`${styles.cardStatus} ${
                      event.status === 'open' ? styles.statusOpen : styles.statusCompleted
                    }`}
                  >
                    {event.status}
                  </span>
                </div>
              </Link>
            ))}
          </div>
        )}
      </div>
      <Footer />
    </div>
  );
}
