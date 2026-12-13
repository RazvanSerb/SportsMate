import { Link } from 'react-router-dom';
import { useAuth } from '../../hooks/useAuth';
import blankProfile from '../../assets/blank-profile.jpg';
import styles from './Dashboard.module.css';

export function DashboardPage() {
  const { user } = useAuth();

  return (
    <div className={styles.page}>
      {/* Watermark background */}
      <div className={styles.watermark} aria-hidden="true">
        <span className={styles.watermarkLine}>MATES</span>
      </div>

      <div className={styles.card}>
        {/* Profile row */}
        <div className={styles.profileRow}>
          <img src={user?.avatar_url || blankProfile} className={styles.avatar} alt="" />
          <h1 className={styles.welcome}>
            Welcome, <span className={styles.name}>{user?.username}</span>
          </h1>
        </div>

        {/* Tagline row */}
        <div className={styles.taglineRow}>
          <p className={styles.tagline}>
            Ready to hit the court? Let's find your perfect match today!
          </p>
        </div>

        {/* Action buttons row */}
        <div className={styles.actions}>
          <Link to="/events" className={`${styles.actionBtn} ${styles.actionBtnAccent}`}>
            <span className={styles.actionBtnInner}>Search Match</span>
          </Link>
          <Link to="/create-event" className={`${styles.actionBtn} ${styles.actionBtnAccent}`}>
            <span className={styles.actionBtnInner}>Create Event</span>
          </Link>
          <Link to="/private" className={`${styles.actionBtn} ${styles.actionBtnBlack}`}>
            <span className={styles.actionBtnInner}>Join Private Session</span>
          </Link>
        </div>
      </div>
    </div>
  );
}
