import { Navigate } from 'react-router-dom'
import { useAuth } from '../context/AuthContext'
import { can } from '../lib/roles'

/**
 * Guards a route by permission: users whose role lacks the permission are
 * redirected back to the dashboard instead of seeing a broken page.
 */
export default function RoleGuard({ permission, children }) {
  const { user } = useAuth()

  if (permission && !can(user?.role, permission)) {
    return <Navigate to="/dashboard" replace />
  }

  return children
}
