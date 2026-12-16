import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import { AuthProvider } from './context/AuthContext'
import ProtectedRoute from './components/ProtectedRoute'
import RoleGuard from './components/RoleGuard'
import Layout from './components/Layout'
import Login from './pages/Login'
import Dashboard from './pages/Dashboard'
import PatientDirectory from './pages/PatientDirectory'
import PatientChart from './pages/PatientChart'
import LabQueue from './pages/LabQueue'
import PharmacyQueue from './pages/PharmacyQueue'
import InventoryStore from './pages/InventoryStore'
import AdminUsers from './pages/AdminUsers'
import NotFound from './pages/NotFound'

export default function App() {
  return (
    <BrowserRouter>
      <AuthProvider>
        <Routes>
          <Route path="/login" element={<Login />} />

          {/* Everything below requires a valid JWT. */}
          <Route element={<ProtectedRoute />}>
            <Route element={<Layout />}>
              <Route index element={<Navigate to="/dashboard" replace />} />
              <Route path="/dashboard" element={<Dashboard />} />
              <Route path="/patients" element={<PatientDirectory />} />
              <Route path="/patients/:patientId" element={<PatientChart />} />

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
                    <PharmacyQueue />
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
                path="/users"
                element={
                  <RoleGuard permission="manageUsers">
                    <AdminUsers />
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
