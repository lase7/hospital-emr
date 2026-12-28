import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import { AuthProvider, useAuth } from './context/AuthContext'
import ProtectedRoute from './components/ProtectedRoute'
import RoleGuard from './components/RoleGuard'
import Layout from './components/Layout'
import PatientPortalLayout from './components/PatientPortalLayout'
import Login from './pages/Login'
import ForgotPassword from './pages/ForgotPassword'
import ResetPassword from './pages/ResetPassword'
import Register from './pages/Register'
import Dashboard from './pages/Dashboard'
import ClinicalWorklist from './pages/ClinicalWorklist'
import NursingWardBoard from './pages/NursingWardBoard'
import PatientDirectory from './pages/PatientDirectory'
import PatientChart from './pages/PatientChart'
import LabQueue from './pages/LabQueue'
import Pharmacy from './pages/Pharmacy'
import InventoryStore from './pages/InventoryStore'
import AdminUsers from './pages/AdminUsers'
import AdminOnboarding from './pages/AdminOnboarding'
import PortalOverview from './pages/PortalOverview'
import PortalAppointments from './pages/PortalAppointments'
import PortalRecords from './pages/PortalRecords'
import PortalScriptural from './pages/PortalScriptural'
import PortalCommunity from './pages/PortalCommunity'
import PortalCircles from './pages/PortalCircles'
import PortalMessages from './pages/PortalMessages'
import PortalBilling from './pages/PortalBilling'
import PortalPrivacy from './pages/PortalPrivacy'
import PortalProfile from './pages/PortalProfile'
import StaffMessages from './pages/StaffMessages'
import StaffAppointments from './pages/StaffAppointments'
import StaffBilling from './pages/StaffBilling'
import AuditLogs from './pages/AuditLogs'
import NotFound from './pages/NotFound'

/** Send each role to its natural landing page. */
function HomeRedirect() {
  const { user } = useAuth()
  return <Navigate to={user?.role === 'patient' ? '/portal' : '/dashboard'} replace />
}

/** Staff console pages are off-limits to the patient role. */
function StaffOnly({ children }) {
  const { user } = useAuth()
  if (user?.role === 'patient') return <Navigate to="/portal" replace />
  return children
}

export default function App() {
  return (
    <BrowserRouter>
      <AuthProvider>
        <Routes>
          <Route path="/login" element={<Login />} />
          {/* Public password-reset flow (no session required). */}
          <Route path="/forgot-password" element={<ForgotPassword />} />
          <Route path="/reset-password" element={<ResetPassword />} />
          <Route path="/register" element={<Register />} />

          {/* Everything below requires a valid JWT. */}
          <Route element={<ProtectedRoute />}>
            {/*
              Patient portal (role: patient).
              < 768px  -> the WhatsApp-style, swipeable MobilePatientShell.
              >= 768px -> the existing desktop console (<Layout />), unchanged.
              PatientPortalLayout picks the right one; only patients may enter.
            */}
            <Route element={<PatientPortalLayout />}>
              <Route
                path="/portal"
                element={
                  <RoleGuard permission="viewPatientPortal">
                    <PortalOverview />
                  </RoleGuard>
                }
              />
              <Route
                path="/portal/appointments"
                element={
                  <RoleGuard permission="viewPatientPortal">
                    <PortalAppointments />
                  </RoleGuard>
                }
              />
              <Route
                path="/portal/records"
                element={
                  <RoleGuard permission="viewPatientPortal">
                    <PortalRecords />
                  </RoleGuard>
                }
              />
              <Route
                path="/portal/scriptural"
                element={
                  <RoleGuard permission="viewPatientPortal">
                    <PortalScriptural />
                  </RoleGuard>
                }
              />
              <Route
                path="/portal/community"
                element={
                  <RoleGuard permission="viewPatientPortal">
                    <PortalCommunity />
                  </RoleGuard>
                }
              />
              <Route
                path="/portal/circles"
                element={
                  <RoleGuard permission="viewPatientPortal">
                    <PortalCircles />
                  </RoleGuard>
                }
              />
              <Route
                path="/portal/messages"
                element={
                  <RoleGuard permission="viewPatientPortal">
                    <PortalMessages />
                  </RoleGuard>
                }
              />
              <Route
                path="/portal/billing"
                element={
                  <RoleGuard permission="viewPatientPortal">
                    <PortalBilling />
                  </RoleGuard>
                }
              />
              <Route
                path="/portal/profile"
                element={
                  <RoleGuard permission="viewPatientPortal">
                    <PortalProfile />
                  </RoleGuard>
                }
              />
              <Route
                path="/portal/privacy"
                element={
                  <RoleGuard permission="viewPatientPortal">
                    <PortalPrivacy />
                  </RoleGuard>
                }
              />
            </Route>

            {/* Staff console. */}
            <Route element={<Layout />}>
              <Route index element={<HomeRedirect />} />
              <Route
                path="/dashboard"
                element={
                  <StaffOnly>
                    <Dashboard />
                  </StaffOnly>
                }
              />
              {/* Doctor clinical worklist: patients ranked by NEWS2 acuity. */}
              <Route
                path="/worklist"
                element={
                  <RoleGuard permission="viewWorklist">
                    <ClinicalWorklist />
                  </RoleGuard>
                }
              />
              {/* Nursing ward board: acuity-sorted admitted patients + SBAR. */}
              <Route
                path="/nursing"
                element={
                  <RoleGuard permission="viewNursing">
                    <NursingWardBoard />
                  </RoleGuard>
                }
              />
              <Route path="/patients" element={<PatientDirectory />} />
              <Route path="/patients/:patientId" element={<PatientChart />} />

              {/* Staff appointments board. */}
              <Route
                path="/appointments"
                element={
                  <RoleGuard permission="viewAppointments">
                    <StaffAppointments />
                  </RoleGuard>
                }
              />

              {/* Staff care-team messaging desk. */}
              <Route
                path="/messages"
                element={
                  <RoleGuard permission="viewMessages">
                    <StaffMessages />
                  </RoleGuard>
                }
              />

              {/* Role-guarded modules (Phase 3). */}
              <Route
                path="/lab"
                element={
                  <RoleGuard permission="viewLab">
                    <LabQueue />
                  </RoleGuard>
                }
              />
              <Route
                path="/pharmacy"
                element={
                  <RoleGuard permission="viewPharmacy">
                    <Pharmacy />
                  </RoleGuard>
                }
              />
              <Route
                path="/inventory"
                element={
                  <RoleGuard permission="viewInventory">
                    <InventoryStore />
                  </RoleGuard>
                }
              />
              <Route
                path="/billing"
                element={
                  <RoleGuard permission="viewBilling">
                    <StaffBilling />
                  </RoleGuard>
                }
              />
              <Route
                path="/users"
                element={
                  <RoleGuard permission="manageUsers">
                    <AdminUsers />
                  </RoleGuard>
                }
              />
              <Route
                path="/onboarding"
                element={
                  <RoleGuard permission="manageOnboarding">
                    <AdminOnboarding />
                  </RoleGuard>
                }
              />
              {/* Security & Compliance: the clinical audit trail (super-admin only). */}
              <Route
                path="/audit-logs"
                element={
                  <RoleGuard permission="viewAuditLog">
                    <AuditLogs />
                  </RoleGuard>
                }
              />
            </Route>
          </Route>

          <Route path="*" element={<NotFound />} />
        </Routes>
      </AuthProvider>
    </BrowserRouter>
  )
}
