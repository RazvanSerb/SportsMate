import { BrowserRouter, Routes, Route } from 'react-router-dom';
import { AuthProvider } from './context/AuthContext';
import { Navbar } from './components/Navbar/Navbar';
import { HomePage } from './pages/Home/Home';
import { LoginPage } from './pages/Login/Login';
import { RegisterPage } from './pages/Register/Register';
import { DashboardPage } from './pages/Dashboard/Dashboard';
import { EventFeedPage } from './pages/EventFeed/EventFeed';
import { EventDetailPage } from './pages/EventDetail/EventDetail';
import { CreateEventPage } from './pages/CreateEvent/CreateEvent';
import { JoinPrivatePage } from './pages/JoinPrivate/JoinPrivate';
import { MyEventsPage } from './pages/MyEvents/MyEvents';
import { ProfilePage } from './pages/Profile/Profile';
import { FeedbackPage } from './pages/Feedback/Feedback';
import { FriendsPage } from './pages/Friends/Friends';
import { useAuth } from './hooks/useAuth';

function AppRoutes() {
  const { isAuthenticated } = useAuth();

  return (
    <Routes>
      <Route path="/" element={isAuthenticated ? <DashboardPage /> : <HomePage />} />
      <Route path="/login" element={<LoginPage />} />
      <Route path="/register" element={<RegisterPage />} />
      <Route path="/events" element={<EventFeedPage />} />
      <Route path="/events/:id" element={<EventDetailPage />} />
      <Route path="/events/:id/feedback" element={<FeedbackPage />} />
      <Route path="/create-event" element={<CreateEventPage />} />
      <Route path="/private" element={<JoinPrivatePage />} />
      <Route path="/my-events" element={<MyEventsPage />} />
      <Route path="/profile" element={<ProfilePage />} />
      <Route path="/profile/:id" element={<ProfilePage />} />
      <Route path="/friends" element={<FriendsPage />} />
    </Routes>
  );
}

export default function App() {
  return (
    <BrowserRouter>
      <AuthProvider>
        <Navbar />
        <AppRoutes />
      </AuthProvider>
    </BrowserRouter>
  );
}
