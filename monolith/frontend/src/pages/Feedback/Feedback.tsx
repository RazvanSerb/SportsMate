import { useState, useEffect } from 'react';
import { useParams, Link } from 'react-router-dom';
import { useAuth } from '../../hooks/useAuth';
import { eventService } from '../../services/events';
import { trustService } from '../../services/trust';
import { userService } from '../../services/users';
import type { Event, Participant } from '../../types/event';
import Footer from '../../components/Footer/Footer';
import Watermark from '../../components/Watermark/Watermark';
import blankProfile from '../../assets/blank-profile.jpg';
import styles from './Feedback.module.css';

export function FeedbackPage() {
  const { id } = useParams<{ id: string }>();
  const { user } = useAuth();
  const eventId = Number(id);

  const [event, setEvent] = useState<Event | null>(null);
  const [participants, setParticipants] = useState<Participant[]>([]);
  const [usernames, setUsernames] = useState<Record<number, string>>({});
  const [ratings, setRatings] = useState<Record<number, number>>({});
  const [submitted, setSubmitted] = useState<Set<number>>(new Set());
  const [loading, setLoading] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState('');
  const [successMsg, setSuccessMsg] = useState('');

  const [attendance, setAttendance] = useState<Record<number, boolean>>({});
  const [attendanceSubmitted, setAttendanceSubmitted] = useState(false);
  const [savingAttendance, setSavingAttendance] = useState(false);

  const isOwner = !!event && !!user && event.owner_id === user.id;

  const loadData = async () => {
    if (!eventId || !user) return;
    setLoading(true);
    try {
      const eventRes = await eventService.getEvent(eventId);
      setEvent(eventRes.data);
      const parts = eventRes.data.participants || [];
      setParticipants(parts);

      const att: Record<number, boolean> = {};
      let hasMarked = false;
      for (const p of parts) {
        if (p.user_id === user.id) continue;
        if (p.status === 'attended') {
          att[p.user_id] = true;
          hasMarked = true;
        } else if (p.status === 'no_show') {
          att[p.user_id] = false;
          hasMarked = true;
        } else if (p.status === 'confirmed') {
          att[p.user_id] = true;
        }
      }
      setAttendance(att);
      setAttendanceSubmitted(hasMarked);

      // Preload already-submitted ratings so users can't double-rate
      try {
        const fbRes = await trustService.getReviewerFeedback(user.id, eventId);
        setSubmitted(new Set(fbRes.data.map((f) => f.reviewee_id)));
      } catch {
        // best-effort: ignore preload failures
      }

      // Fetch usernames for all non-self participants so the UI can show real names
      const names: Record<number, string> = {};
      const ownerId = eventRes.data.owner_id;
      for (const p of parts) {
        if (p.user_id === user.id) continue;
        if (!p.is_friend && ownerId !== user.id && p.user_id !== ownerId) continue;
        try {
          const u = await userService.getUser(p.user_id, eventId);
          names[p.user_id] = u.data.username;
        } catch {
          // best-effort: ignore individual lookup failures
        }
      }
      setUsernames(names);
    } catch {
      setError('Failed to load event.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadData();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [eventId, user?.id]);

  const otherParticipants = participants.filter(
    (p) =>
      p.user_id !== user?.id &&
      (p.status === 'confirmed' ||
        p.status === 'attended' ||
        p.status === 'no_show')
  );

  // For rating, only those marked present (or already attended) are eligible
  const rateableParticipants = otherParticipants.filter(
    (p) => p.status === 'attended' || (attendanceSubmitted && attendance[p.user_id])
  );

  const setRating = (userId: number, score: number) => {
    setRatings((prev) => ({ ...prev, [userId]: score }));
  };

  const toggleAttendance = (userId: number, present: boolean) => {
    setAttendance((prev) => ({ ...prev, [userId]: present }));
  };

  const handleSaveAttendance = async () => {
    if (!event) return;
    if (otherParticipants.length === 0) {
      setAttendanceSubmitted(true);
      return;
    }
    setSavingAttendance(true);
    setError('');
    try {
      const payload: Record<number, boolean> = {};
      for (const p of otherParticipants) {
        payload[p.user_id] = !!attendance[p.user_id];
      }
      await eventService.markAttendance(event.id, payload);
      setAttendanceSubmitted(true);
      setSuccessMsg('Attendance saved.');
      await loadData();
    } catch (err: unknown) {
      const msg =
        err && typeof err === 'object' && 'message' in err
          ? (err as { message: string }).message
          : 'Failed to save attendance.';
      setError(msg);
    } finally {
      setSavingAttendance(false);
    }
  };

  const handleSubmit = async () => {
    if (!user) return;
    setSubmitting(true);
    setError('');
    setSuccessMsg('');

    let successCount = 0;
    for (const [userIdStr, score] of Object.entries(ratings)) {
      const revieweeId = Number(userIdStr);
      if (submitted.has(revieweeId)) continue;
      try {
        await trustService.submitFeedback({
          reviewer_id: user.id,
          reviewee_id: revieweeId,
          event_id: eventId,
          score,
        });
        setSubmitted((prev) => new Set(prev).add(revieweeId));
        successCount++;
      } catch (err: unknown) {
        const msg =
          err && typeof err === 'object' && 'message' in err
            ? (err as { message: string }).message
            : `Failed to submit feedback for User #${revieweeId}`;
        if (msg.toLowerCase().includes('already')) {
          setSubmitted((prev) => new Set(prev).add(revieweeId));
        } else {
          setError(msg);
        }
      }
    }

    if (successCount > 0) {
      setSuccessMsg(`Feedback submitted for ${successCount} participant(s)!`);
    }
    setSubmitting(false);
  };

  if (loading) {
    return (
      <div className={styles.page}>
        <div className={styles.loading}>Loading…</div>
      </div>
    );
  }

  const isCompleted = event?.status === 'completed';
  // Attendance is considered marked once at least one participant has an
  // organizer-decided status (attended / no_show). Until then, nobody can rate.
  const attendanceMarked = participants.some(
    (p) => p.status === 'attended' || p.status === 'no_show'
  );
  // Organizers see the attendance step first; everyone (organizer included)
  // can only rate after attendance has been marked.
  const canRate = isOwner ? attendanceSubmitted : attendanceMarked;

  return (
    <div className={styles.page}>
      <Watermark />
      <div className={styles.container}>
        <Link to={`/events/${eventId}`} className={styles.backLink}>
          ← Back to event
        </Link>

        <div className={styles.card}>
          <div className={styles.header}>
            <h1 className={styles.title}>Rate Players</h1>
            <p className={styles.subtitle}>
              {isCompleted
                ? isOwner && !attendanceSubmitted
                  ? 'First, check who actually attended. You can rate players after.'
                  : 'Rate the participants from this event'
                : 'Feedback is available after the event is completed'}
            </p>
          </div>

          {!isCompleted && (
            <div className={styles.emptyState}>
              This event hasn't been completed yet. Check back later!
            </div>
          )}

          {isCompleted && (
            <>
              {error && <div className={styles.error}>{error}</div>}
              {successMsg && <div className={styles.success}>{successMsg}</div>}

              {/* Organizer-only attendance step */}
              {isOwner && !attendanceSubmitted && (
                <>
                  {otherParticipants.length === 0 ? (
                    <div className={styles.emptyState}>
                      No participants to check.
                    </div>
                  ) : (
                    <>
                      {otherParticipants.map((p) => (
                        <div key={p.user_id} className={styles.participantCard}>
                          <div className={styles.participantInfo}>
                            <img
                              src={blankProfile}
                              className={styles.participantAvatar}
                              alt=""
                            />
                            <span className={styles.participantName}>
                              {usernames[p.user_id] || `User #${p.user_id}`}
                            </span>
                          </div>
                          <div style={{ display: 'flex', gap: '0.5rem' }}>
                            <button
                              type="button"
                              className={
                                attendance[p.user_id]
                                  ? styles.starActive
                                  : styles.starInactive
                              }
                              style={{
                                padding: '0.35rem 0.9rem',
                                borderRadius: '999px',
                                border: 'none',
                                cursor: 'pointer',
                                fontWeight: 600,
                                fontSize: '0.8rem',
                              }}
                              onClick={() => toggleAttendance(p.user_id, true)}
                            >
                              Present
                            </button>
                            <button
                              type="button"
                              className={
                                attendance[p.user_id] === false
                                  ? styles.starActive
                                  : styles.starInactive
                              }
                              style={{
                                padding: '0.35rem 0.9rem',
                                borderRadius: '999px',
                                border: 'none',
                                cursor: 'pointer',
                                fontWeight: 600,
                                fontSize: '0.8rem',
                              }}
                              onClick={() => toggleAttendance(p.user_id, false)}
                            >
                              Absent
                            </button>
                          </div>
                        </div>
                      ))}
                      <button
                        className={styles.submit}
                        onClick={handleSaveAttendance}
                        disabled={savingAttendance}
                      >
                        {savingAttendance ? 'Saving…' : 'Save Attendance →'}
                      </button>
                    </>
                  )}
                </>
              )}

              {/* Waiting for organizer to mark attendance */}
              {!isOwner && !attendanceMarked && (
                <div className={styles.emptyState}>
                  Waiting for the organizer to mark attendance. Rating will be
                  available once attendance is recorded.
                </div>
              )}

              {/* Rating step */}
              {canRate && (
                <>
                  {rateableParticipants.length === 0 ? (
                    <div className={styles.emptyState}>
                      {isOwner
                        ? 'No attended participants to rate.'
                        : 'No other participants to rate.'}
                    </div>
                  ) : (
                    <>
                      {rateableParticipants.map((p) => (
                        <div key={p.user_id} className={styles.participantCard}>
                          <div className={styles.participantInfo}>
                            <img
                              src={blankProfile}
                              className={styles.participantAvatar}
                              alt=""
                            />
                            <span className={styles.participantName}>
                              {p.is_self
                                ? 'You'
                                : usernames[p.user_id] || `User #${p.user_id}`}
                            </span>
                          </div>
                          {submitted.has(p.user_id) ? (
                            <span className={styles.alreadySubmitted}>
                              ✓ Submitted
                            </span>
                          ) : (
                            <div className={styles.ratingGroup}>
                              {[1, 2, 3, 4, 5].map((star) => (
                                <button
                                  key={star}
                                  type="button"
                                  className={`${styles.starBtn} ${
                                    (ratings[p.user_id] || 0) >= star
                                      ? styles.starActive
                                      : styles.starInactive
                                  }`}
                                  onClick={() => setRating(p.user_id, star)}
                                >
                                  ★
                                </button>
                              ))}
                            </div>
                          )}
                        </div>
                      ))}

                      <button
                        className={styles.submit}
                        onClick={handleSubmit}
                        disabled={
                          submitting ||
                          Object.keys(ratings).filter(
                            (k) => !submitted.has(Number(k))
                          ).length === 0 ||
                          rateableParticipants.every((p) =>
                            submitted.has(p.user_id)
                          )
                        }
                      >
                        {submitting ? 'Submitting…' : 'Submit Feedback →'}
                      </button>
                    </>
                  )}
                </>
              )}
            </>
          )}
        </div>
      </div>
      <Footer />
    </div>
  );
}
