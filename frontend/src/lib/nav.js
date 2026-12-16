import {
  FlaskConical,
  LayoutDashboard,
  Package,
  Pill,
  UserCog,
  Users,
} from 'lucide-react'
import { can } from './roles'

/**
 * Primary navigation. `permission` (when set) is checked against the signed-in
 * user's role to decide whether the item is shown / reachable.
 */
export const NAV_ITEMS = [
  { to: '/dashboard', label: 'Dashboard', icon: LayoutDashboard, end: true, group: 'clinical', permission: null },
  { to: '/patients', label: 'Patients', icon: Users, group: 'clinical', permission: 'viewPatients' },
  { to: '/lab', label: 'Lab Queue', icon: FlaskConical, group: 'clinical', permission: 'viewLab' },
  { to: '/pharmacy', label: 'Pharmacy', icon: Pill, group: 'operations', permission: 'viewPharmacy' },
  { to: '/inventory', label: 'Inventory', icon: Package, group: 'operations', permission: 'viewInventory' },
  { to: '/users', label: 'User Management', icon: UserCog, group: 'operations', permission: 'manageUsers' },
]

export const NAV_GROUPS = [
  { key: 'clinical', label: 'Clinical' },
  { key: 'operations', label: 'Operations' },
]

/** Nav items visible to a given role, grouped for rendering. */
export function navItemsFor(role) {
  return NAV_ITEMS.filter((item) => !item.permission || can(role, item.permission))
}
