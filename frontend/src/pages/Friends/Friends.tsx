import { useState, useEffect, useCallback } from 'react';
import { Link } from 'react-router-dom';
import { useAuth } from '../../hooks/useAuth';
import { socialService } from '../../services/social';
import { userService } from '../../services/users';
import type { Friendship } from '../../types/social';
import Footer from '../../components/Footer/Footer';
import Watermark from '../../components/Watermark/Watermark';
import blankProfile from '../../assets/blank-profile.jpg';
import styles from './Friends.module.css';

export function FriendsPage() {
  const { user } = useAuth();
  const [friendships, setFriendships] = useState<Friendship[]>([]);
  const [usernames, setUsernames] = useState<Record<number, string>>({});
  const [loading, setLoading] = useState(true);
  const [searchUsername, setSearchUsername] = useState('');
  const [searchLoading, setSearchLoading] = useState(false);
  const [error, setError] = useState('');
  const [successMsg, setSuccessMsg] = useState('');

  const fetchFriendships = useCallback(async () => {
    if (!user) return;
    setLoading(true);
    try {
      const res = await socialService.getFriendships(user.id);
      setFriendships(res.data);
      const ids = new Set<number>();
      for (const f of res.data) {
        ids.add(f.requester_id === user.id ? f.addressee_id : f.requester_id);
      }
      const entries = await Promise.all(
        Array.from(ids).map(async (uid) => {
          try {
            const u = await userService.getUser(uid);
            return [uid, u.data.username] as const;
          } catch {
            return [uid, ''] as const;
          }
        })
      );
      const map: Record<number, string> = {};
      for (const [uid, name] of entries) {
        if (name) map[uid] = name;
      }
      setUsernames(map);
    } catch {
      setFriendships([]);
    } finally {
      setLoading(false);
    }
  }, [user]);

  useEffect(() => {
    fetchFriendships();
  }, [fetchFriendships]);

  const accepted = friendships.filter((f) => f.status === 'accepted');
  const pendingIncoming = friendships.filter(
    (f) => f.status === 'pending' && f.addressee_id === user?.id
  );
  const pendingOutgoing = friendships.filter(
    (f) => f.status === 'pending' && f.requester_id === user?.id
  );

  const getFriendId = (f: Friendship) =>
    f.requester_id === user?.id ? f.addressee_id : f.requester_id;

  const handleSearch = async () => {
    if (!user || !searchUsername.trim()) return;
    setSearchLoading(true);
    setError('');
    setSuccessMsg('');

    try {
      const res = await userService.getUserByUsername(searchUsername.trim());
      const found = res.data;
      if (found.id === user.id) {
        setError("You can't add yourself as a friend.");
        return;
      }
      await socialService.sendFriendRequest(user.id, found.id);
      setSuccessMsg(`Friend request sent to ${found.username}!`);
      setSearchUsername('');
      await fetchFriendships();
    } catch (err: unknown) {
      const msg =
        err && typeof err === 'object' && 'message' in err
          ? (err as { message: string }).message
          : 'User not found or request failed.';
      setError(msg);
    } finally {
      setSearchLoading(false);
    }
  };

  const handleAccept = async (friendshipId: number) => {
    setError('');
    try {
      await socialService.acceptFriendRequest(friendshipId);
      await fetchFriendships();
    } catch {
      setError('Failed to accept request.');
    }
  };

  const handleRemove = async (friendshipId: number) => {
    setError('');
    try {
      await socialService.removeFriend(friendshipId);
      await fetchFriendships();
    } catch {
      setError('Failed to remove friend.');
    }
  };

  return (
    <div className={styles.page}>
      <Watermark />
      <div className={styles.container}>
        <div className={styles.header}>
          <h1 className={styles.title}>Friends</h1>
          <p className={styles.subtitle}>Manage your connections</p>
        </div>

        <div className={styles.card}>
          <h2 className={styles.sectionTitle}>Add Friend</h2>
          {error && <div className={styles.error}>{error}</div>}
          {successMsg && <div className={styles.success}>{successMsg}</div>}
          <div className={styles.searchRow}>
            <input
              type="text"
              placeholder="Search by username…"
              value={searchUsername}
              onChange={(e) => setSearchUsername(e.target.value)}
              className={styles.searchInput}
              onKeyDown={(e) => {
                if (e.key === 'Enter') handleSearch();
              }}
            />
            <button
              className={styles.searchBtn}
              onClick={handleSearch}
              disabled={searchLoading || !searchUsername.trim()}
            >
              {searchLoading ? 'Searching…' : 'Send Request'}
            </button>
          </div>
        </div>

        {pendingIncoming.length > 0 && (
          <div className={styles.card}>
            <h2 className={styles.sectionTitle}>
              Pending Requests ({pendingIncoming.length})
            </h2>
            <div className={styles.friendList}>
              {pendingIncoming.map((f) => (
                <div key={f.id} className={styles.friendRow}>
                  <Link to={`/profile/${getFriendId(f)}`} className={styles.friendInfo}>
                    <img src={blankProfile} className={styles.friendAvatar} alt="" />
                    <span className={styles.friendName}>
                      {usernames[getFriendId(f)] || `User #${getFriendId(f)}`}
                    </span>
                  </Link>
                  <div className={styles.friendActions}>
                    <button
                      className={styles.acceptBtn}
                      onClick={() => handleAccept(f.id)}
                    >
                      Accept
                    </button>
                    <button
                      className={styles.removeBtn}
                      onClick={() => handleRemove(f.id)}
                    >
                      Decline
                    </button>
                  </div>
                </div>
              ))}
            </div>
          </div>
        )}

        <div className={styles.card}>
          <h2 className={styles.sectionTitle}>
            My Friends ({accepted.length})
          </h2>
          {loading ? (
            <div className={styles.loading}>Loading…</div>
          ) : accepted.length === 0 ? (
            <div className={styles.emptyState}>
              No friends yet. Search for a username above to connect!
            </div>
          ) : (
            <div className={styles.friendList}>
              {accepted.map((f) => (
                <div key={f.id} className={styles.friendRow}>
                  <Link to={`/profile/${getFriendId(f)}`} className={styles.friendInfo}>
                    <img src={blankProfile} className={styles.friendAvatar} alt="" />
                    <span className={styles.friendName}>
                      {usernames[getFriendId(f)] || `User #${getFriendId(f)}`}
                    </span>
                  </Link>
                  <div className={styles.friendActions}>
                    <button
                      className={styles.removeBtn}
                      onClick={() => handleRemove(f.id)}
                    >
                      Remove
                    </button>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>

        {pendingOutgoing.length > 0 && (
          <div className={styles.card}>
            <h2 className={styles.sectionTitle}>
              Sent Requests ({pendingOutgoing.length})
            </h2>
            <div className={styles.friendList}>
              {pendingOutgoing.map((f) => (
                <div key={f.id} className={styles.friendRow}>
                  <Link to={`/profile/${getFriendId(f)}`} className={styles.friendInfo}>
                    <img src={blankProfile} className={styles.friendAvatar} alt="" />
                    <span className={styles.friendName}>
                      {usernames[getFriendId(f)] || `User #${getFriendId(f)}`}
                    </span>
                  </Link>
                  <span className={styles.pendingChip}>Pending</span>
                </div>
              ))}
            </div>
          </div>
        )}
      </div>
      <Footer />
    </div>
  );
}
