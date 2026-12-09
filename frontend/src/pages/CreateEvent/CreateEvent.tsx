import { useState, useCallback, type FormEvent } from 'react';
import { useNavigate } from 'react-router-dom';
import { useAuth } from '../../hooks/useAuth';
import { eventService } from '../../services/events';
import Footer from '../../components/Footer/Footer';
import styles from './CreateEvent.module.css';

const SPORTS = [
  'Football',
  'Basketball',
  'Tennis',
  'Volleyball',
  'Badminton',
  'Table Tennis',
  'Running',
  'Cycling',
  'Swimming',
  'Hiking',
  'Cricket',
  'Baseball',
  'Rugby',
  'Hockey',
  'Golf',
  'Handball',
  'Futsal',
  'Squash',
  'Boxing',
  'Gym / Workout',
  'Yoga',
  'Other',
];

export function CreateEventPage() {
  const { user } = useAuth();
  const navigate = useNavigate();

  const [sport, setSport] = useState('');
  const [location, setLocation] = useState('');
  const [startTime, setStartTime] = useState('');
  const [endTime, setEndTime] = useState('');
  const [maxPlayers, setMaxPlayers] = useState('');
  const [isPrivate, setIsPrivate] = useState(false);
  const [privateCode, setPrivateCode] = useState('');

  // 6 characters, without look-alikes such as 0/O and 1/I.
  const generateCode = useCallback(
    () =>
      Array.from(
        crypto.getRandomValues(new Uint8Array(6)),
        (b) => 'ABCDEFGHJKLMNPQRSTUVWXYZ23456789'[b % 32]
      ).join(''),
    []
  );

  const handleTogglePrivate = () => {
    const next = !isPrivate;
    setIsPrivate(next);
    if (next && !privateCode) setPrivateCode(generateCode());
  };
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setError('');

    if (!sport || !location || !startTime || !endTime || !maxPlayers) {
      setError('Please fill in all required fields.');
      return;
    }

    if (isPrivate && !privateCode) {
      setError('Please provide a private code for the event.');
      return;
    }

    const players = parseInt(maxPlayers, 10);
    if (isNaN(players) || players < 2) {
      setError('Max players must be at least 2.');
      return;
    }

    if (new Date(endTime) <= new Date(startTime)) {
      setError('End time must be after start time.');
      return;
    }

    if (!user) return;

    setLoading(true);
    try {
      const res = await eventService.createEvent({
        owner_id: user.id,
        sport,
        location,
        start_time: new Date(startTime).toISOString(),
        end_time: new Date(endTime).toISOString(),
        max_players: players,
        visibility: isPrivate ? 'private' : 'public',
        private_code: isPrivate ? privateCode : undefined,
      });
      navigate(`/events/${res.data.id}`);
    } catch (err: unknown) {
      const msg =
        err && typeof err === 'object' && 'message' in err
          ? (err as { message: string }).message
          : 'Failed to create event.';
      setError(msg);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className={styles.page}>
      <div className={styles.content}>
        <div className={styles.card}>
          <div className={styles.header}>
            <h1 className={styles.title}>Create Event</h1>
            <p className={styles.subtitle}>Set up a new game for your mates</p>
          </div>

          <form onSubmit={handleSubmit} className={styles.form}>
            {error && <div className={styles.error}>{error}</div>}

            <div className={styles.field}>
              <label htmlFor="sport" className={styles.label}>
                Sport
              </label>
              <select
                id="sport"
                value={sport}
                onChange={(e) => setSport(e.target.value)}
                className={styles.input}
              >
                <option value="" disabled>
                  Select a sport…
                </option>
                {SPORTS.map((s) => (
                  <option key={s} value={s}>
                    {s}
                  </option>
                ))}
              </select>
            </div>

            <div className={styles.field}>
              <label htmlFor="location" className={styles.label}>
                Location
              </label>
              <input
                id="location"
                type="text"
                value={location}
                onChange={(e) => setLocation(e.target.value)}
                className={styles.input}
                placeholder="e.g. Central Park Court 3"
              />
            </div>

            <div className={styles.field}>
              <label htmlFor="date" className={styles.label}>
                Date
              </label>
              <input
                id="date"
                type="date"
                value={startTime ? startTime.split('T')[0] : ''}
                onChange={(e) => {
                  const date = e.target.value;
                  const startT = startTime ? startTime.split('T')[1] || '12:00' : '12:00';
                  const endT = endTime ? endTime.split('T')[1] || '13:00' : '13:00';
                  setStartTime(`${date}T${startT}`);
                  setEndTime(`${date}T${endT}`);
                }}
                className={styles.input}
              />
            </div>

            <div className={styles.row}>
              <div className={styles.field}>
                <label htmlFor="startTime" className={styles.label}>
                  Start Time
                </label>
                <input
                  id="startTime"
                  type="time"
                  value={startTime ? startTime.split('T')[1] || '' : ''}
                  onChange={(e) => {
                    const date = startTime ? startTime.split('T')[0] : new Date().toISOString().split('T')[0];
                    setStartTime(`${date}T${e.target.value}`);
                  }}
                  className={styles.input}
                />
              </div>
              <div className={styles.field}>
                <label htmlFor="endTime" className={styles.label}>
                  End Time
                </label>
                <input
                  id="endTime"
                  type="time"
                  value={endTime ? endTime.split('T')[1] || '' : ''}
                  onChange={(e) => {
                    const date = endTime ? endTime.split('T')[0] : (startTime ? startTime.split('T')[0] : new Date().toISOString().split('T')[0]);
                    setEndTime(`${date}T${e.target.value}`);
                  }}
                  className={styles.input}
                />
              </div>
            </div>

            <div className={styles.field}>
              <label htmlFor="maxPlayers" className={styles.label}>
                Max Players
              </label>
              <input
                id="maxPlayers"
                type="number"
                min="2"
                value={maxPlayers}
                onChange={(e) => setMaxPlayers(e.target.value)}
                className={styles.input}
                placeholder="Minimum 2"
              />
            </div>

            <div className={styles.toggleRow}>
              <div
                className={`${styles.toggle} ${isPrivate ? styles.toggleActive : ''}`}
                onClick={handleTogglePrivate}
                role="switch"
                aria-checked={isPrivate}
                tabIndex={0}
                onKeyDown={(e) => {
                  if (e.key === 'Enter' || e.key === ' ') {
                    e.preventDefault();
                    handleTogglePrivate();
                  }
                }}
              >
                <div className={styles.toggleKnob} />
              </div>
              <span className={styles.toggleLabel}>Private Event</span>
            </div>

            {isPrivate && (
              <div className={styles.field}>
                <label htmlFor="privateCode" className={styles.label}>
                  Private Code
                </label>
                <div className={styles.codeRow}>
                  <input
                    id="privateCode"
                    type="text"
                    value={privateCode}
                    readOnly
                    className={`${styles.input} ${styles.inputCode}`}
                  />
                  <button
                    type="button"
                    className={styles.codeRegenBtn}
                    onClick={() => setPrivateCode(generateCode())}
                  >
                    Regenerate
                  </button>
                </div>
              </div>
            )}

            <button
              type="submit"
              className={styles.submit}
              disabled={loading}
            >
              {loading ? 'Creating…' : 'Create Event →'}
            </button>
          </form>
        </div>
      </div>
      <Footer />
    </div>
  );
}
