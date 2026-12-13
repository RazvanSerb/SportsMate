import { Link, useNavigate } from 'react-router-dom';
import { useAuth } from '../../hooks/useAuth';
import styles from './Navbar.module.css';

export function Navbar() {
  const { user, isAuthenticated, logout } = useAuth();
  const navigate = useNavigate();

  const handleLogout = () => {
    logout();
    navigate('/login');
  };

  return (
    <nav className={styles.navbar}>
      <div className={styles.bar}>
        {/* Left side */}
        <div className={styles.side}>
          {isAuthenticated ? (
            <>
              <Link to="/my-events" className={styles.pill}>
                My Events
              </Link>
              <Link to="/friends" className={styles.pill}>
                Friends
              </Link>
            </>
          ) : (
            <span />
          )}
        </div>

        {/* Center logo */}
        <Link to="/" className={styles.logo}>
          <svg className={styles.logoIcon} viewBox="0 0 256 256" fill="none" stroke="currentColor" strokeWidth="16" strokeLinecap="round" strokeLinejoin="round" width="28" height="28" xmlns="http://www.w3.org/2000/svg">
            <circle cx="128" cy="128" r="112" />
            <line x1="128" y1="16" x2="128" y2="240" />
            <path d="M16,128 C16,128 72,100 72,56" />
            <path d="M240,128 C240,128 184,100 184,56" />
            <path d="M16,128 C16,128 72,156 72,200" />
            <path d="M240,128 C240,128 184,156 184,200" />
            <line x1="16" y1="128" x2="240" y2="128" />
          </svg>
          <span className={styles.logoText}>SPORTSMATE</span>
        </Link>

        {/* Right side */}
        <div className={styles.side}>
          {isAuthenticated ? (
            <>
              <Link to="/profile" className={styles.pillAccent}>
                {user?.username}
              </Link>
              <button onClick={handleLogout} className={styles.pill}>
                Log Out →
              </button>
            </>
          ) : (
            <>
              <Link to="/login" className={styles.pill}>
                Log In
              </Link>
              <Link to="/register" className={styles.pillAccent}>
                Register →
              </Link>
            </>
          )}
        </div>
      </div>
    </nav>
  );
}
