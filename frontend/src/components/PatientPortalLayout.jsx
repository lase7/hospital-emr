import { Navigate } from 'react-router-dom'
import { useAuth } from '../context/AuthContext'
import useMediaQuery from '../lib/useMediaQuery'
import Layout from './Layout'
import MobilePatientShell from './MobilePatientShell'

/**
 * Chooses the patient-portal experience:
 *
 *   • < 768px  -> the WhatsApp-style, swipeable <MobilePatientShell /> which
 *                 renders every portal section as a full-width pane.
 *   • >= 768px -> the existing desktop console (<Layout /> + <Outlet />), so
 *                 the sidebar/header chrome is completely unchanged.
 *
 * Only the `patient` role may enter; anyone else is bounced to the staff
 * dashboard (the per-route <RoleGuard>s still protect the desktop Outlet too).
 */
export default function PatientPortalLayout() {
  const { user } = useAuth()
  const isMobile = useMediaQuery('(max-width: 767.98px)')

  if (user?.role !== 'patient') {
    return <Navigate to="/dashboard" replace />
  }

  if (isMobile) {
    return <MobilePatientShell />
  }

  return <Layout />
}
