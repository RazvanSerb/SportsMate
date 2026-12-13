import { useState, useEffect } from 'react';
import { useParams, Link } from 'react-router-dom';
import { useAuth } from '../../hooks/useAuth';
import { userService } from '../../services/users';
import { trustService } from '../../services/trust';
import { eventService } from '../../services/events';
import type { UserProfile, Feedback } from '../../types/social';
import type { TrustScore } from '../../types/social';
import type { EventWithMembership } from '../../types/event';
import Footer from '../../components/Footer/Footer';
import Watermark from '../../components/Watermark/Watermark';
import blankProfile from '../../assets/blank-profile.jpg';
import styles from './Profile.module.css';

const SPORTS = [
  'Football', 'Basketball', 'Tennis', 'Volleyball', 'Badminton',
  'Table Tennis', 'Running', 'Cycling', 'Swimming', 'Hiking',
  'Cricket', 'Baseball', 'Rugby', 'Hockey', 'Golf', 'Handball',
  'Futsal', 'Squash', 'Boxing', 'Gym / Workout', 'Yoga', 'Other',
];

function TrustStars({ score }: { score: number }) {
  const rounded = Math.round(score);
  return (
    <div className={styles.trustStars}>
      {[1, 2, 3, 4, 5].map((i) => (
        <span key={i} className={i <= rounded ? styles.starFilled : styles.starEmpty}>
          ★
        </span>
      ))}
    </div>
  );
}

function mostPlayedSport(events: EventWithMembership[]): string | null {
  const counts: Record<string, number> = {};
  for (const e of events) {
    if (e.sport) counts[e.sport] = (counts[e.sport] || 0) + 1;
  }
  const entries = Object.entries(counts).sort((a, b) => b[1] - a[1]);
  return entries[0]?.[0] ?? null;
}

export function ProfilePage() {
  const { id } = useParams<{ id: string }>();
  const { user: currentUser, updateUser } = useAuth();

  const profileId = id ? Number(id) : currentUser?.id;
  const isOwnProfile = profileId === currentUser?.id;

  const [profile, setProfile] = useState<UserProfile | null>(null);
  const [trust, setTrust] = useState<TrustScore | null>(null);
  const [events, setEvents] = useState<EventWithMembership[]>([]);
  const [feedbacks, setFeedbacks] = useState<Feedback[]>([]);
  const [reviewerNames, setReviewerNames] = useState<Record<number, string>>({});
  const [loading, setLoading] = useState(true);

  const [editing, setEditing] = useState(false);
  const [editUsername, setEditUsername] = useState('');
  const [editSport, setEditSport] = useState('');
  const [editAvatar, setEditAvatar] = useState('');
  const [saving, setSaving] = useState(false);
  const [editError, setEditError] = useState('');

  useEffect(() => {
    if (!profileId) return;
    setLoading(true);

    Promise.all([
      userService.getUser(profileId).catch(() => null),
      trustService.getTrustScore(profileId).catch(() => null),
      eventService.getUserEvents(profileId).catch(() => null),
      trustService.getUserFeedback(profileId).catch(() => null),
    ]).then(async ([profileRes, trustRes, eventsRes, feedbackRes]) => {
      if (profileRes) setProfile(profileRes.data);
      if (trustRes) setTrust(trustRes.data);
      if (eventsRes) setEvents(eventsRes.data);
      if (feedbackRes) {
        setFeedbacks(feedbackRes.data);
        const ids = Array.from(new Set(feedbackRes.data.map((f) => f.reviewer_id)));
        const names: Record<number, string> = {};
        for (const rid of ids) {
          try {
            const u = await userService.getUser(rid);
            names[rid] = u.data.username;
          } catch {
            /* ignore */
          }
        }
        setReviewerNames(names);
      }
      setLoading(false);
    });
  }, [profileId]);

  const startEdit = () => {
    if (!profile) return;
    setEditUsername(profile.username);
    setEditSport(profile.favourite_sport || '');
    setEditAvatar(profile.avatar_url || '');
    setEditError('');
    setEditing(true);
  };

  const handleSave = async () => {
    if (!profileId || !profile) return;
    setSaving(true);
    setEditError('');
    try {
      const res = await userService.updateUser(profileId, {
        username: editUsername || undefined,
        favourite_sport: editSport || null,
        avatar_url: editAvatar || null,
      });
      setProfile(res.data);
      if (isOwnProfile && currentUser) {
        updateUser({
          ...currentUser,
          username: res.data.username,
          email: res.data.email ?? currentUser.email,
          avatar_url: res.data.avatar_url ?? null,
        });
      }
      setEditing(false);
    } catch (err: unknown) {
      const msg =
        err && typeof err === 'object' && 'message' in err
          ? (err as { message: string }).message
          : 'Failed to save changes.';
      setEditError(msg);
    } finally {
      setSaving(false);
    }
  };

  if (loading) {
    return (
      <div className={styles.page}>
        <div className={styles.loading}>Loading profile…</div>
      </div>
    );
  }

  // Without created_at only the name was returned (not a friend yet).
  if (!profile || !profile.created_at) {
    return (
      <div className={styles.page}>
        <div className={styles.container}>
          <div className={styles.loading}>Profile not available. You can only view your friends' profiles.</div>
        </div>
      </div>
    );
  }

  const completedEvents = events.filter((e) => e.status === 'completed').length;
  const totalEvents = events.length;
  const topSport = mostPlayedSport(events);

  return (
    <div className={styles.page}>
      <Watermark />
      <div className={styles.container}>
        <div className={styles.card}>
          <div className={styles.profileHeader}>
            <img
              src={profile.avatar_url || blankProfile}
              className={styles.avatar}
              alt=""
              onError={(e) => { (e.target as HTMLImageElement).src = blankProfile; }}
            />
            <div className={styles.profileInfo}>
              <h1 className={styles.username}>{profile.username}</h1>
              {isOwnProfile && <span className={styles.email}>{profile.email}</span>}
              {profile.favourite_sport && (
                <span className={styles.sportTag}>{profile.favourite_sport}</span>
              )}
            </div>
            {isOwnProfile && !editing && (
              <button className={styles.editBtn} onClick={startEdit}>
                Edit Profile
              </button>
            )}
          </div>

          {editing && (
            <div className={styles.editForm}>
              {editError && <div className={styles.editError}>{editError}</div>}
              <div className={styles.editField}>
                <label className={styles.editLabel}>Username</label>
                <input
                  type="text"
                  value={editUsername}
                  onChange={(e) => setEditUsername(e.target.value)}
                  className={styles.editInput}
                />
              </div>
              <div className={styles.editField}>
                <label className={styles.editLabel}>Favourite Sport</label>
                <select
                  value={editSport}
                  onChange={(e) => setEditSport(e.target.value)}
                  className={styles.editSelect}
                >
                  <option value="">None</option>
                  {SPORTS.map((s) => (
                    <option key={s} value={s}>{s}</option>
                  ))}
                </select>
              </div>
              <div className={styles.editField}>
                <label className={styles.editLabel}>Avatar URL</label>
                <input
                  type="text"
                  value={editAvatar}
                  onChange={(e) => setEditAvatar(e.target.value)}
                  className={styles.editInput}
                  placeholder="https://…"
                />
              </div>
              <div className={styles.editActions}>
                <button className={styles.saveBtn} onClick={handleSave} disabled={saving}>
                  {saving ? 'Saving…' : 'Save Changes'}
                </button>
                <button className={styles.cancelBtn} onClick={() => setEditing(false)} disabled={saving}>
                  Cancel
                </button>
              </div>
            </div>
          )}

          {trust && (
            <div className={styles.trustSection}>
              <div>
                <span className={styles.trustLabel}>Trust Score</span>
                <div style={{ display: 'flex', alignItems: 'center', gap: '0.75rem', marginTop: '0.35rem' }}>
                  <TrustStars score={trust.score} />
                  <span className={styles.trustScore}>
                    {trust.score.toFixed(1)}
                    <span className={styles.trustScoreSuffix}> / 5</span>
                  </span>
                </div>
              </div>
            </div>
          )}
        </div>

        <div className={styles.card}>
          <h2 className={styles.sectionTitle}>Stats</h2>
          <div className={styles.statsGrid}>
            <div className={styles.statItem}>
              <span className={styles.statValue}>{totalEvents}</span>
              <span className={styles.statLabel}>Events</span>
            </div>
            <div className={styles.statItem}>
              <span className={styles.statValue}>{completedEvents}</span>
              <span className={styles.statLabel}>Completed</span>
            </div>
            <div className={styles.statItem}>
              <span className={styles.statValue}>{feedbacks.length}</span>
              <span className={styles.statLabel}>Reviews</span>
            </div>
          </div>
          {topSport && (
            <div className={styles.mostPlayed}>
              Most played: <strong>{topSport}</strong>
            </div>
          )}
        </div>

        {feedbacks.length > 0 && (
          <div className={styles.card}>
            <h2 className={styles.sectionTitle}>Recent Feedback</h2>
            <div className={styles.feedbackList}>
              {feedbacks.slice(0, 10).map((fb) => (
                <Link
                  key={fb.id}
                  to={`/events/${fb.event_id}`}
                  className={styles.feedbackRow}
                  style={{ textDecoration: 'none', color: 'inherit' }}
                >
                  <span className={styles.feedbackInfo}>
                    From {reviewerNames[fb.reviewer_id] || `User #${fb.reviewer_id}`} · Event #{fb.event_id}
                  </span>
                  <span className={styles.feedbackScore}>
                    {fb.score} / 5
                  </span>
                </Link>
              ))}
            </div>
          </div>
        )}
      </div>
      <Footer />
    </div>
  );
}
