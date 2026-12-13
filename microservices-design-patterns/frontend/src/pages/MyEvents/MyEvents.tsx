import { useState, useEffect } from 'react';
import { Link } from 'react-router-dom';
import { useAuth } from '../../hooks/useAuth';
import { eventService } from '../../services/events';
import type { EventWithMembership } from '../../types/event';
import Footer from '../../components/Footer/Footer';
import Watermark from '../../components/Watermark/Watermark';
import styles from './MyEvents.module.css';

function formatDate(iso: string) {
  return new Date(iso).toLocaleDateString('en-US', {
    weekday: 'short',
    month: 'short',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  });
}

function membershipChip(membership: string, eventStatus: string) {
  if (eventStatus === 'completed') {
    return { label: 'Completed', className: styles.chipCompleted };
  }
  switch (membership) {
    case 'owner':
      return { label: 'Organizer', className: styles.chipOwner };
    case 'confirmed':
      return { label: 'Confirmed', className: styles.chipConfirmed };
    case 'pending':
      return { label: 'Pending', className: styles.chipPending };
    case 'rejected':
      return { label: 'Rejected', className: styles.chipRejected };
    default:
      return { label: membership, className: styles.chipCompleted };
  }
}

export function MyEventsPage() {
  const { user } = useAuth();
  const [events, setEvents] = useState<EventWithMembership[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    if (!user) return;
    setLoading(true);
    eventService
      .getUserEvents(user.id)
      .then((res) => setEvents(res.data))
      .catch(() => setEvents([]))
      .finally(() => setLoading(false));
  }, [user]);

  return (
    <div className={styles.page}>
      <Watermark />
      <div className={styles.container}>
        <div className={styles.header}>
          <h1 className={styles.title}>My Events</h1>
          <p className={styles.subtitle}>Events you've created or joined</p>
        </div>

        {loading ? (
          <div className={styles.loading}>Loading your events…</div>
        ) : events.length === 0 ? (
          <div className={styles.emptyState}>
            You haven't joined or created any events yet.
          </div>
        ) : (
          <div className={styles.list}>
            {events.map((ev) => {
              const chip = membershipChip(ev.membership, ev.status);
              return (
                <Link
                  key={ev.id}
                  to={`/events/${ev.id}`}
                  className={styles.card}
                >
                  <div className={styles.cardLeft}>
                    <span className={styles.sportBadge}>{ev.sport}</span>
                    <div className={styles.cardInfo}>
                      <span className={styles.cardLocation}>{ev.location}</span>
                      <span className={styles.cardDate}>
                        {formatDate(ev.start_time)}
                      </span>
                    </div>
                  </div>
                  <div className={styles.cardRight}>
                    <span className={`${styles.chip} ${chip.className}`}>
                      {chip.label}
                    </span>
                  </div>
                </Link>
              );
            })}
          </div>
        )}
      </div>
      <Footer />
    </div>
  );
}
