import { createBrowserRouter } from 'react-router-dom'
import { AppLayout } from '../components/layout/AppLayout'
import { RequireAuth } from '../components/guards/RequireAuth'
import { RequireRole } from '../components/guards/RequireRole'

import LandingPage from '../pages/LandingPage'
import LoginPage from '../pages/auth/LoginPage'
import RegisterPage from '../pages/auth/RegisterPage'

import StudentDashboard from '../pages/student/StudentDashboard'
import StudentProfile from '../pages/student/StudentProfile'
import StudentInterviews from '../pages/student/StudentInterviews'
import InterviewPage from '../pages/student/InterviewPage'
import InterviewWaitingRoom from '../pages/student/InterviewWaitingRoom'
import NewInterviewPage from '../pages/student/NewInterviewPage'
import ReportPage from '../pages/student/ReportPage'
import CreditsPage from '../pages/student/CreditsPage'
import RecommendationsPage from '../pages/student/RecommendationsPage'
import FilesPage from '../pages/student/FilesPage'

import TrainerDashboard from '../pages/trainer/TrainerDashboard'
import TrainerProfile from '../pages/trainer/TrainerProfile'
import SessionsPage from '../pages/trainer/SessionsPage'
import SessionDetailPage from '../pages/trainer/SessionDetailPage'
import GroupDetailPage from '../pages/trainer/GroupDetailPage'
import InterviewsPage from '../pages/trainer/InterviewsPage'
import StudentsPage from '../pages/trainer/StudentsPage'
import TrainerCreditsPage from '../pages/trainer/CreditsPage'
import ReportsPage from '../pages/trainer/ReportsPage'

import NotFoundPage from '../pages/NotFoundPage'
import AdminDashboard from '../pages/admin/AdminDashboard'
import AdminProfile from '../pages/admin/AdminProfile'
import InstitutionsPage from '../pages/admin/InstitutionsPage'
import InstitutionDetailPage from '../pages/admin/InstitutionDetailPage'
import TrainersPage from '../pages/admin/TrainersPage'
import TrainerDetailPage from '../pages/admin/TrainerDetailPage'
import QuestionsPage from '../pages/admin/QuestionsPage'
import RubricsPage from '../pages/admin/RubricsPage'
import ConfigurationsPage from '../pages/admin/ConfigurationsPage'
import TransfersPage from '../pages/admin/TransfersPage'
import AnalyticsPage from '../pages/admin/AnalyticsPage'


export const router = createBrowserRouter([
  { path: '/login', element: <LoginPage /> },
  { path: '/register', element: <RegisterPage /> },
  { path: '/register/:groupKey', element: <RegisterPage /> },
  {
    path: '/student',
    element: (
      <RequireAuth>
        <RequireRole allowedRoles={['STUDENT']}>
          <AppLayout />
        </RequireRole>
      </RequireAuth>
    ),
    children: [
      { index: true, element: <StudentDashboard /> },
      { path: 'profile', element: <StudentProfile /> },
      { path: 'interviews', element: <StudentInterviews /> },
      { path: 'interviews/new', element: <NewInterviewPage /> },
      { path: 'interviews/:id/waiting', element: <InterviewWaitingRoom /> },
      { path: 'interviews/:id', element: <InterviewPage /> },
      { path: 'reports/:id', element: <ReportPage /> },
      { path: 'credits', element: <CreditsPage /> },
      { path: 'recommendations', element: <RecommendationsPage /> },
      { path: 'files', element: <FilesPage /> },
    ],
  },
  {
    path: '/trainer',
    element: (
      <RequireAuth>
        <RequireRole allowedRoles={['TRAINER']}>
          <AppLayout />
        </RequireRole>
      </RequireAuth>
    ),
    children: [
      { index: true, element: <TrainerDashboard /> },
      { path: 'profile', element: <TrainerProfile /> },
      { path: 'sessions', element: <SessionsPage /> },
      { path: 'sessions/:id', element: <SessionDetailPage /> },
      { path: 'groups/:id', element: <GroupDetailPage /> },
      { path: 'interviews', element: <InterviewsPage /> },
      { path: 'students', element: <StudentsPage /> },
      { path: 'credits', element: <TrainerCreditsPage /> },
      { path: 'reports', element: <ReportsPage /> },
    ],
  },
  {
    path: '/admin',
    element: (
      <RequireAuth>
        <RequireRole allowedRoles={['SUPER_ADMIN']}>
          <AppLayout />
        </RequireRole>
      </RequireAuth>
    ),
    children: [
      { index: true, element: <AdminDashboard /> },
      { path: 'profile', element: <AdminProfile /> },
      { path: 'institutions', element: <InstitutionsPage /> },
      { path: 'institutions/:id', element: <InstitutionDetailPage /> },
      { path: 'trainers', element: <TrainersPage /> },
      { path: 'trainers/:id', element: <TrainerDetailPage /> },
      { path: 'questions', element: <QuestionsPage /> },
      { path: 'rubrics', element: <RubricsPage /> },
      { path: 'configurations', element: <ConfigurationsPage /> },
      { path: 'transfers', element: <TransfersPage /> },
      { path: 'analytics', element: <AnalyticsPage /> },
    ],
  },
  { path: '/', element: <LandingPage /> },
  { path: '*', element: <NotFoundPage /> },
])
