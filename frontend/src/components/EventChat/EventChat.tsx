import { useState, useEffect, useRef, useCallback } from 'react';
import { useAuth } from '../../hooks/useAuth';
import { socialService } from '../../services/social';
import type { Message } from '../../types/social';
import styles from './EventChat.module.css';

interface EventChatProps {
  eventId: number;
  isParticipant: boolean;
  usernames?: Record<number, string>;
}

function formatTime(iso: string) {
  return new Date(iso).toLocaleTimeString('en-US', {
    hour: '2-digit',
    minute: '2-digit',
  });
}

const POLL_INTERVAL = 3000;

export function EventChat({ eventId, isParticipant, usernames }: EventChatProps) {
  const { user } = useAuth();
  const [messages, setMessages] = useState<Message[]>([]);
  const [input, setInput] = useState('');
  const [sending, setSending] = useState(false);
  const listRef = useRef<HTMLDivElement>(null);
  const lastIdRef = useRef<number | undefined>(undefined);

  const fetchMessages = useCallback(async () => {
    try {
      const res = await socialService.getMessages(eventId, lastIdRef.current);
      if (res.data.length > 0) {
        setMessages((prev) => {
          const existingIds = new Set(prev.map((m) => m.id));
          const newMsgs = res.data.filter((m) => !existingIds.has(m.id));
          if (newMsgs.length === 0) return prev;
          return [...prev, ...newMsgs];
        });
        lastIdRef.current = res.data[res.data.length - 1].id;
      }
    } catch {
      /* silently fail polling */
    }
  }, [eventId]);

  useEffect(() => {
    if (!isParticipant) return;
    fetchMessages();
    const interval = setInterval(fetchMessages, POLL_INTERVAL);
    return () => clearInterval(interval);
  }, [fetchMessages, isParticipant]);

  useEffect(() => {
    if (listRef.current) {
      listRef.current.scrollTop = listRef.current.scrollHeight;
    }
  }, [messages]);

  const handleSend = async () => {
    if (!user || !input.trim()) return;
    setSending(true);
    try {
      await socialService.sendMessage(eventId, user.id, input.trim());
      setInput('');
      await fetchMessages();
    } catch {
      /* send failed */
    } finally {
      setSending(false);
    }
  };

  if (!isParticipant) {
    return (
      <div className={styles.chatContainer}>
        <div className={styles.chatHeader}>
          <span className={styles.chatTitle}>Event Chat</span>
        </div>
        <div className={styles.disabledNotice}>
          Join this event to access the chat.
        </div>
      </div>
    );
  }

  return (
    <div className={styles.chatContainer}>
      <div className={styles.chatHeader}>
        <span className={styles.chatTitle}>Event Chat</span>
        <span className={styles.chatStatus}>Live</span>
      </div>

      {messages.length === 0 ? (
        <div className={styles.emptyChat}>
          No messages yet. Start the conversation!
        </div>
      ) : (
        <div className={styles.messageList} ref={listRef}>
          {messages.map((msg) => {
            const isOwn = msg.sender_id === user?.id;
            return (
              <div
                key={msg.id}
                className={`${styles.messageItem} ${
                  isOwn ? styles.messageOwn : styles.messageOther
                }`}
              >
                <div className={styles.messageMeta}>
                  {!isOwn && (
                    <span className={styles.messageSender}>
                      {usernames?.[msg.sender_id] || `User #${msg.sender_id}`}
                    </span>
                  )}
                  <span className={styles.messageTime}>
                    {formatTime(msg.created_at)}
                  </span>
                </div>
                <div className={styles.messageBubble}>{msg.body}</div>
              </div>
            );
          })}
        </div>
      )}

      <div className={styles.inputBar}>
        <input
          type="text"
          value={input}
          onChange={(e) => setInput(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === 'Enter' && !e.shiftKey) {
              e.preventDefault();
              handleSend();
            }
          }}
          className={styles.chatInput}
          placeholder="Type a message…"
        />
        <button
          className={styles.sendBtn}
          onClick={handleSend}
          disabled={sending || !input.trim()}
        >
          Send
        </button>
      </div>
    </div>
  );
}
