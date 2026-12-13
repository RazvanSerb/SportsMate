import { useState, useEffect, useCallback, useRef } from 'react';
import { useParams, Link } from 'react-router-dom';
import { useAuth } from '../../hooks/useAuth';
import { eventService } from '../../services/events';
import { trustService } from '../../services/trust';
import { userService } from '../../services/users';
import { EventChat } from '../../components/EventChat/EventChat';
import type { Event } from '../../types/event';
import type { Participant } from '../../types/event';
import type { TrustScore } from '../../types/social';
import Footer from '../../components/Footer/Footer';
import Watermark from '../../components/Watermark/Watermark';
import blankProfile from '../../assets/blank-profile.jpg';
import styles from './EventDetail.module.css';

function formatDate(iso: string) {
  return new Date(iso).toLocaleDateString('en-US', {
    weekday: 'long',
    month: 'long',
    day: 'numeric',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  });
}

export function EventDetailPage() {
  const { id } = useParams<{ id: string }>();
  const { user } = useAuth();

  const [event, setEvent] = useState<Event | null>(null);
  const [participants, setParticipants] = useState<Participant[]>([]);
  const [trustScores, setTrustScores] = useState<Record<number, TrustScore>>({});
  const [usernames, setUsernames] = useState<Record<number, string>>({});
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [actionLoading, setActionLoading] = useState(false);
  const [copied, setCopied] = useState(false);
  const [showAttendance, setShowAttendance] = useState(false);
  const [attendance, setAttendance] = useState<Record<number, boolean>>({});
  const pollingRef = useRef<ReturnType<typeof setInterval> | null>(null);

  const eventId = Number(id);
  const isOwner = event?.owner_id === user?.id;
  const myParticipation = participants.find((p) => p.user_id === user?.id);
  const isJoined =
    myParticipation?.status === 'confirmed' || myParticipation?.status === 'attended';
  const isPending = myParticipation?.status === 'pending';
  const confirmedCount = participants.filter(
    (p) => p.status === 'confirmed' || p.status === 'attended'
  ).length;
  const isFull = event ? confirmedCount >= event.max_players : false;

  const fetchData = useCallback(async () => {
    if (!eventId) return;
    setLoading(true);
    try {
      const eventRes = await eventService.getEvent(eventId);
      setEvent(eventRes.data);
      const parts = eventRes.data.participants || [];
      setParticipants(parts);

      const scores: Record<number, TrustScore> = {};
      for (const p of parts) {
        try {
          const ts = await trustService.getTrustScore(p.user_id);
          scores[p.user_id] = ts.data;
        } catch {
          /* trust service may not be available */
        }
      }
      setTrustScores(scores);

      const names: Record<number, string> = {};
      const ownerId = eventRes.data.owner_id;
      const amParticipant = parts.some((q) => q.is_self);
      for (const p of parts) {
        if (p.is_self) continue;
        // Names are visible to friends, and between the organizer and participants.
        const viaEvent = ownerId === user?.id || (amParticipant && p.user_id === ownerId);
        if (!p.is_friend && !viaEvent) continue;
        try {
          const u = await userService.getUser(p.user_id, eventId);
          names[p.user_id] = u.data.username;
        } catch {
          /* ignore */
        }
      }
      setUsernames(names);
    } catch {
      setError('Failed to load event details.');
    } finally {
      setLoading(false);
    }
  }, [eventId, user?.id]);

  const fetchParticipants = useCallback(async () => {
    if (!eventId) return;
    try {
      const eventRes = await eventService.getEvent(eventId);
      setParticipants(eventRes.data.participants || []);
    } catch {
      /* silent */
    }
  }, [eventId]);

  useEffect(() => {
    fetchData();
  }, [fetchData]);

  useEffect(() => {
    pollingRef.current = setInterval(fetchParticipants, 5000);
    return () => {
      if (pollingRef.current) clearInterval(pollingRef.current);
    };
  }, [fetchParticipants]);

  const handleJoin = async () => {
    if (!user || !event) return;
    setActionLoading(true);
    setError('');
    try {
      await eventService.joinEvent(event.id, user.id);
      await fetchData();
    } catch (err: unknown) {
      const msg =
        err && typeof err === 'object' && 'message' in err
          ? (err as { message: string }).message
          : 'Failed to join event.';
      setError(msg);
    } finally {
      setActionLoading(false);
    }
  };

  const handleLeave = async () => {
    if (!user || !event) return;
    setActionLoading(true);
    setError('');
    try {
      await eventService.leaveEvent(event.id, user.id);
      await fetchData();
    } catch {
      setError('Failed to leave event.');
    } finally {
      setActionLoading(false);
    }
  };

  const handleApprove = async (userId: number) => {
    if (!event) return;
    setActionLoading(true);
    setError('');
    try {
      await eventService.approveParticipant(event.id, userId);
      await fetchData();
    } catch {
      setError('Failed to approve participant.');
    } finally {
      setActionLoading(false);
    }
  };

  const handleDeny = async (userId: number) => {
    if (!event) return;
    setActionLoading(true);
    setError('');
    try {
      await eventService.rejectParticipant(event.id, userId);
      await fetchData();
    } catch {
      setError('Failed to deny participant.');
    } finally {
      setActionLoading(false);
    }
  };

  const handleKick = async (userId: number) => {
    if (!event) return;
    if (!window.confirm('Remove this participant from the event?')) return;
    setActionLoading(true);
    setError('');
    try {
      await eventService.kickParticipant(event.id, userId);
      await fetchData();
    } catch (err: unknown) {
      const msg =
        err && typeof err === 'object' && 'message' in err
          ? (err as { message: string }).message
          : 'Failed to kick participant.';
      setError(msg);
    } finally {
      setActionLoading(false);
    }
  };

  const handleStart = async () => {
    if (!event) return;
    setActionLoading(true);
    setError('');
    try {
      await eventService.startEvent(event.id);
      await fetchData();
    } catch {
      setError('Failed to start event.');
    } finally {
      setActionLoading(false);
    }
  };

  const openAttendanceStep = () => {
    // Pre-fill attendance: confirmed participants default to "present".
    const init: Record<number, boolean> = {};
    for (const p of participants) {
      if (p.user_id === user?.id) continue;
      if (p.status === 'attended') init[p.user_id] = true;
      else if (p.status === 'no_show') init[p.user_id] = false;
      else if (p.status === 'confirmed') init[p.user_id] = true;
    }
    setAttendance(init);
    setShowAttendance(true);
  };

  const handleConfirmComplete = async () => {
    if (!event) return;
    setActionLoading(true);
    setError('');
    try {
      // Build attendance payload only for confirmed-ish participants.
      const payload: Record<number, boolean> = {};
      for (const p of participants) {
        if (p.user_id === user?.id) continue;
        if (
          p.status === 'confirmed' ||
          p.status === 'attended' ||
          p.status === 'no_show'
        ) {
          payload[p.user_id] = !!attendance[p.user_id];
        }
      }
      await eventService.completeEvent(
        event.id,
        Object.keys(payload).length ? payload : undefined
      );
      setShowAttendance(false);
      await fetchData();
    } catch {
      setError('Failed to complete event.');
    } finally {
      setActionLoading(false);
    }
  };

  const handleCopyCode = () => {
    if (event?.private_code) {
      navigator.clipboard.writeText(event.private_code);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    }
  };

  const statusClass = (status: string) => {
    switch (status) {
      case 'confirmed':
      case 'attended':
        return styles.statusConfirmed;
      case 'pending':
        return styles.statusPending;
      case 'rejected':
      case 'no_show':
        return styles.statusRejected;
      default:
        return '';
    }
  };

  if (loading) {
    return (
      <div className={styles.page}>
        <div className={styles.loading}>Loading event…</div>
      </div>
    );
  }

  if (!event) {
    return (
      <div className={styles.page}>
        <div className={styles.container}>
          <div className={styles.error}>{error || 'Event not found.'}</div>
          <Link to="/events" className={styles.backLink}>
            ← Back to events
          </Link>
        </div>
      </div>
    );
  }

  return (
    <div className={styles.page}>
      <Watermark />
      <div className={styles.container}>
        <Link to="/events" className={styles.backLink}>
          ← Back to events
        </Link>

        <div className={styles.card}>
          <div className={styles.topRow}>
            <span className={styles.sportBadge}>{event.sport}</span>
            <span
              className={`${styles.statusBadge} ${
                event.status === 'open'
                  ? styles.statusOpen
                  : event.status === 'in_progress'
                  ? styles.statusInProgress
                  : styles.statusCompleted
              }`}
            >
              {event.status}
            </span>
          </div>

          <h1 className={styles.eventTitle}>{event.location}</h1>

          <div className={styles.metaGrid}>
            <div className={styles.metaItem}>
              <span className={styles.metaLabel}>Start</span>
              <span className={styles.metaValue}>
                {formatDate(event.start_time)}
              </span>
            </div>
            <div className={styles.metaItem}>
              <span className={styles.metaLabel}>End</span>
              <span className={styles.metaValue}>
                {formatDate(event.end_time)}
              </span>
            </div>
            <div className={styles.metaItem}>
              <span className={styles.metaLabel}>Players</span>
              <span className={styles.metaValue}>
                {confirmedCount} / {event.max_players}
              </span>
            </div>
            <div className={styles.metaItem}>
              <span className={styles.metaLabel}>Visibility</span>
              <span className={styles.metaValue}>{event.visibility}</span>
            </div>
          </div>

          {error && <div className={styles.error}>{error}</div>}

          {isPending && (
            <div className={`${styles.notice} ${styles.noticeWarning}`}>
              You're on the waiting list. The organizer will review your request.
            </div>
          )}

          {isFull && !isJoined && !isPending && !isOwner && (
            <div className={`${styles.notice} ${styles.noticeInfo}`}>
              This event is currently full.
            </div>
          )}

          {(event.status === 'open' || event.status === 'in_progress') && (
            <div className={styles.actions}>
              {event.status === 'open' && !isOwner && !isJoined && !isPending && (
                <button
                  className={styles.btnAccent}
                  onClick={handleJoin}
                  disabled={actionLoading || isFull}
                >
                  {actionLoading ? 'Joining…' : 'Join Event →'}
                </button>
              )}
              {(isJoined || isPending) && !isOwner && (
                <button
                  className={styles.btnDanger}
                  onClick={handleLeave}
                  disabled={actionLoading}
                >
                  {actionLoading ? 'Leaving…' : 'Leave Event'}
                </button>
              )}
              {isOwner && event.status === 'open' && (
                <button
                  className={styles.btnAccent}
                  onClick={handleStart}
                  disabled={actionLoading}
                >
                  {actionLoading ? 'Starting…' : 'Start Event →'}
                </button>
              )}
              {isOwner && (
                <button
                  className={styles.btnDark}
                  onClick={openAttendanceStep}
                  disabled={actionLoading}
                >
                  Mark as Complete
                </button>
              )}
            </div>
          )}

          {isOwner && event.visibility === 'private' && event.private_code && (
            <div className={styles.inviteSection}>
              <span className={styles.metaLabel}>Invite Code</span>
              <div className={styles.inviteCode}>
                <span className={styles.inviteCodeText}>
                  {event.private_code}
                </span>
                <button className={styles.copyBtn} onClick={handleCopyCode}>
                  {copied ? '✓ Copied' : 'Copy'}
                </button>
              </div>
            </div>
          )}
        </div>

        <div className={styles.card}>
          <h2 className={styles.sectionTitle}>
            Participants ({participants.length})
          </h2>
          {participants.length === 0 ? (
            <div className={styles.loading}>No participants yet.</div>
          ) : (
            <div className={styles.participantList}>
              {participants.map((p) => (
                <div key={p.user_id} className={styles.participantRow}>
                  <div className={styles.participantInfo}>
                    <img
                      src={blankProfile}
                      className={styles.participantAvatar}
                      alt=""
                    />
                    {p.is_self ? (
                      <span className={styles.participantName}>You</span>
                    ) : (
                      <Link
                        to={`/profile/${p.user_id}`}
                        className={styles.participantName}
                      >
                        {usernames[p.user_id] || `User #${p.user_id}`}
                      </Link>
                    )}
                    {p.user_id === event.owner_id && (
                      <span className={styles.friendBadge}>Organizer</span>
                    )}
                    {p.is_friend && (
                      <span className={styles.friendBadge}>Friend</span>
                    )}
                    {trustScores[p.user_id] && (
                      <span className={styles.trustBadge}>
                        ★ {trustScores[p.user_id].score.toFixed(1)}
                      </span>
                    )}
                  </div>
                  <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
                    <span
                      className={`${styles.participantStatus} ${statusClass(
                        p.status
                      )}`}
                    >
                      {p.status}
                    </span>
                    {isOwner && p.status === 'pending' && (
                      <>
                        <button
                          className={styles.approveBtn}
                          onClick={() => handleApprove(p.user_id)}
                          disabled={actionLoading}
                        >
                          Approve
                        </button>
                        <button
                          className={styles.denyBtn}
                          onClick={() => handleDeny(p.user_id)}
                          disabled={actionLoading}
                        >
                          Deny
                        </button>
                      </>
                    )}
                    {isOwner &&
                      !p.is_self &&
                      p.status === 'confirmed' &&
                      event.status === 'open' && (
                        <button
                          className={styles.denyBtn}
                          onClick={() => handleKick(p.user_id)}
                          disabled={actionLoading}
                        >
                          Kick
                        </button>
                      )}
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>

        {event.status === 'completed' && (isJoined || isOwner) && (
          <div className={styles.card}>
            <Link to={`/events/${event.id}/feedback`} className={styles.btnAccent} style={{ textDecoration: 'none', display: 'inline-block', textAlign: 'center' }}>
              Rate Players →
            </Link>
          </div>
        )}

        {(isJoined || isOwner) && (
          <EventChat
            eventId={event.id}
            isParticipant={isJoined || isOwner}
            usernames={usernames}
          />
        )}
      </div>

      {showAttendance && (
        <div
          style={{
            position: 'fixed',
            inset: 0,
            background: 'rgba(0,0,0,0.55)',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            zIndex: 1000,
            padding: '1rem',
          }}
          onClick={() => !actionLoading && setShowAttendance(false)}
        >
          <div
            className={styles.card}
            style={{ maxWidth: 520, width: '100%', maxHeight: '85vh', overflowY: 'auto' }}
            onClick={(e) => e.stopPropagation()}
          >
            <h2 className={styles.sectionTitle}>Mark Attendance</h2>
            <p style={{ marginTop: 0, marginBottom: '1rem', opacity: 0.8 }}>
              Confirm who actually attended. This is required to complete the event.
            </p>
            {error && <div className={styles.error}>{error}</div>}
            <div className={styles.participantList}>
              {participants.filter(
                (p) =>
                  p.user_id !== user?.id &&
                  (p.status === 'confirmed' ||
                    p.status === 'attended' ||
                    p.status === 'no_show')
              ).length === 0 ? (
                <div className={styles.loading}>No participants to check.</div>
              ) : (
                participants
                  .filter(
                    (p) =>
                      p.user_id !== user?.id &&
                      (p.status === 'confirmed' ||
                        p.status === 'attended' ||
                        p.status === 'no_show')
                  )
                  .map((p) => (
                    <div key={p.user_id} className={styles.participantRow}>
                      <span className={styles.participantName}>
                        {usernames[p.user_id] || `User #${p.user_id}`}
                      </span>
                      <div style={{ display: 'flex', gap: '0.5rem' }}>
                        <button
                          type="button"
                          className={
                            attendance[p.user_id] === true
                              ? styles.approveBtn
                              : styles.denyBtn
                          }
                          style={{ opacity: attendance[p.user_id] === true ? 1 : 0.55 }}
                          onClick={() =>
                            setAttendance((prev) => ({ ...prev, [p.user_id]: true }))
                          }
                        >
                          Present
                        </button>
                        <button
                          type="button"
                          className={
                            attendance[p.user_id] === false
                              ? styles.denyBtn
                              : styles.approveBtn
                          }
                          style={{ opacity: attendance[p.user_id] === false ? 1 : 0.55 }}
                          onClick={() =>
                            setAttendance((prev) => ({ ...prev, [p.user_id]: false }))
                          }
                        >
                          Absent
                        </button>
                      </div>
                    </div>
                  ))
              )}
            </div>
            <div
              style={{
                display: 'flex',
                gap: '0.75rem',
                justifyContent: 'flex-end',
                marginTop: '1.25rem',
              }}
            >
              <button
                className={styles.btnDanger}
                onClick={() => setShowAttendance(false)}
                disabled={actionLoading}
              >
                Cancel
              </button>
              <button
                className={styles.btnDark}
                onClick={handleConfirmComplete}
                disabled={actionLoading}
              >
                {actionLoading ? 'Completing…' : 'Confirm & Complete'}
              </button>
            </div>
          </div>
        </div>
      )}

      <Footer />
    </div>
  );
}
