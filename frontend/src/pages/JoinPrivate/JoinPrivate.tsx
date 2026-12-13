import { useState, useRef, type KeyboardEvent, type ClipboardEvent } from 'react';
import { useNavigate } from 'react-router-dom';
import { useAuth } from '../../hooks/useAuth';
import { eventService } from '../../services/events';
import Footer from '../../components/Footer/Footer';
import styles from './JoinPrivate.module.css';

export function JoinPrivatePage() {
  const { user } = useAuth();
  const navigate = useNavigate();

  const [digits, setDigits] = useState<string[]>(['', '', '', '', '', '']);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);
  const inputRefs = useRef<(HTMLInputElement | null)[]>([]);

  const handleDigitChange = (index: number, value: string) => {
    const digit = value.replace(/[^a-z0-9]/gi, '').slice(-1).toUpperCase();
    const newDigits = [...digits];
    newDigits[index] = digit;
    setDigits(newDigits);
    if (digit && index < 5) {
      inputRefs.current[index + 1]?.focus();
    }
  };

  const handleKeyDown = (index: number, e: KeyboardEvent<HTMLInputElement>) => {
    if (e.key === 'Backspace' && !digits[index] && index > 0) {
      inputRefs.current[index - 1]?.focus();
    }
  };

  const handlePaste = (e: ClipboardEvent<HTMLInputElement>) => {
    e.preventDefault();
    const text = e.clipboardData.getData('text').replace(/[^a-z0-9]/gi, '').toUpperCase().slice(0, 6);
    const newDigits = ['', '', '', '', '', ''];
    for (let i = 0; i < text.length; i++) {
      newDigits[i] = text[i];
    }
    setDigits(newDigits);
    const nextEmpty = newDigits.findIndex((d) => !d);
    inputRefs.current[nextEmpty === -1 ? 5 : nextEmpty]?.focus();
  };

  const handleSubmit = async () => {
    setError('');
    const code = digits.join('');

    if (code.length < 6) {
      setError('Please enter all 6 characters of the code.');
      return;
    }

    if (!user) return;

    setLoading(true);
    try {
      const res = await eventService.joinPrivateEvent(code);
      const joinedId = res.data.event_id;
      navigate(`/events/${joinedId}`);
    } catch (err: unknown) {
      const msg =
        err && typeof err === 'object' && 'message' in err
          ? (err as { message: string }).message
          : 'Failed to join private event. Check the code and try again.';
      setError(msg);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className={styles.page}>
      <div className={styles.watermark} aria-hidden="true">
        <span className={styles.watermarkLine}>MATES</span>
      </div>
      <div className={styles.content}>
        <div className={styles.card}>
          <div className={styles.header}>
            <h1 className={styles.title}>Join Private</h1>
            <p className={styles.subtitle}>Enter the 6-character code shared by the organizer</p>
          </div>

          {error && <div className={styles.error}>{error}</div>}

          <div className={styles.field}>
            <label className={styles.label}>Private Code</label>
            <div className={styles.pinRow}>
              {digits.map((digit, i) => (
                <input
                  key={i}
                  ref={(el) => { inputRefs.current[i] = el; }}
                  type="text"
                  autoCapitalize="characters"
                  maxLength={1}
                  value={digit}
                  onChange={(e) => handleDigitChange(i, e.target.value)}
                  onKeyDown={(e) => handleKeyDown(i, e)}
                  onPaste={handlePaste}
                  onFocus={(e) => e.target.select()}
                  className={styles.pinBox}
                />
              ))}
            </div>
          </div>

          <button
            type="button"
            className={styles.submit}
            onClick={handleSubmit}
            disabled={loading}
          >
            {loading ? 'Joining…' : 'Join Event →'}
          </button>
        </div>
      </div>
      <Footer />
    </div>
  );
}
