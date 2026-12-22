import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import { Spinner } from './components/UI'
import { AuthProvider, useAuth } from './context/AuthContext'
import { PeriodProvider } from './context/PeriodContext'
import { ThemeProvider } from './context/ThemeContext'
import AppLayout from './layouts/AppLayout'
import LandingPage from './pages/LandingPage'
import {
  ForgotPasswordPage,
  LoginPage,
  RegisterPage,
  ResetPasswordPage,
} from './pages/AuthPages'
import OnboardingPage from './pages/OnboardingPage'
import DashboardPage from './pages/DashboardPage'
import TransactionsPage from './pages/TransactionsPage'
import AddTransactionPage from './pages/AddTransactionPage'
import ImportStatementPage from './pages/ImportStatementPage'
import CashFlowPage from './pages/CashFlowPage'
import BudgetsPage from './pages/BudgetsPage'
import SavingsGoalsPage from './pages/SavingsGoalsPage'
import SubscriptionsPage from './pages/SubscriptionsPage'
import AIAssistantPage from './pages/AIAssistantPage'
import FinancialHealthPage from './pages/FinancialHealthPage'
import SimulatorPage from './pages/SimulatorPage'
import ReportsPage from './pages/ReportsPage'
import NotificationsPage from './pages/NotificationsPage'
import {
  ConnectedAccountsPage,
  SecurityPrivacyPage,
  SettingsPage,
} from './pages/SettingsPages'

function ProtectedRoute({ children }) {
  const { user, loading } = useAuth()
  if (loading) return <div className="min-h-screen flex items-center justify-center"><Spinner label="Checking session..." /></div>
  if (!user) return <Navigate to="/login" replace />
  return children
}

function GuestOnly({ children }) {
  const { user, loading } = useAuth()
  if (loading) return <div className="min-h-screen flex items-center justify-center"><Spinner /></div>
  if (user) return <Navigate to={user.onboarding_completed ? '/dashboard' : '/onboarding'} replace />
  return children
}

export default function App() {
  return (
    <ThemeProvider>
      <AuthProvider>
        <PeriodProvider>
          <BrowserRouter>
          <Routes>
            {/* Public Marketing & Auth Routes */}
            <Route path="/" element={<LandingPage />} />
            <Route path="/register" element={<GuestOnly><RegisterPage /></GuestOnly>} />
            <Route path="/login" element={<GuestOnly><LoginPage /></GuestOnly>} />
            <Route path="/forgot-password" element={<ForgotPasswordPage />} />
            <Route path="/reset-password" element={<ResetPasswordPage />} />

            {/* Onboarding */}
            <Route
              path="/onboarding"
              element={
                <ProtectedRoute>
                  <OnboardingPage />
                </ProtectedRoute>
              }
            />

            {/* Authenticated App Shell */}
            <Route
              element={
                <ProtectedRoute>
                  <AppLayout />
                </ProtectedRoute>
              }
            >
              <Route path="/dashboard" element={<DashboardPage />} />
              <Route path="/transactions" element={<TransactionsPage />} />
              <Route path="/transactions/new" element={<AddTransactionPage />} />
              <Route path="/imports" element={<ImportStatementPage />} />
              <Route path="/cash-flow" element={<CashFlowPage />} />
              <Route path="/budgets" element={<BudgetsPage />} />
              <Route path="/savings-goals" element={<SavingsGoalsPage />} />
              <Route path="/subscriptions" element={<SubscriptionsPage />} />
              <Route path="/ai-assistant" element={<AIAssistantPage />} />
              <Route path="/financial-health" element={<FinancialHealthPage />} />
              <Route path="/simulator" element={<SimulatorPage />} />
              <Route path="/reports" element={<ReportsPage />} />
              <Route path="/notifications" element={<NotificationsPage />} />
              <Route path="/settings" element={<SettingsPage />} />
              <Route path="/security" element={<SecurityPrivacyPage />} />
              <Route path="/connected-accounts" element={<ConnectedAccountsPage />} />
            </Route>

            <Route path="*" element={<Navigate to="/" replace />} />
          </Routes>
        </BrowserRouter>
        </PeriodProvider>
      </AuthProvider>
    </ThemeProvider>
  )
}
