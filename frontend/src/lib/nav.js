import {
  BedDouble,
  BookHeart,
  CalendarClock,
  ClipboardList,
  FlaskConical,
  HeartHandshake,
  LayoutDashboard,
  ListChecks,
  MessagesSquare,
  Package,
  Pill,
  Radio,
  Receipt,
  ShieldCheck,
  UserCog,
  UserPlus,
  UserRound,
  Users,
} from 'lucide-react'
import { can } from './roles'

/**
 * Primary navigation. `permission` (when set) is checked against the signed-in
 * user's role to decide whether the item is shown / reachable.
 */
export const NAV_ITEMS = [
  // Patient portal (role: patient only).
  { to: '/portal', label: 'Overview', icon: LayoutDashboard, end: true, group: 'portal', permission: 'viewPatientPortal' },
  { to: '/portal/appointments', label: 'Appointments', icon: CalendarClock, group: 'portal', permission: 'viewPatientPortal' },
  { to: '/portal/records', label: 'Medical Records', icon: ClipboardList, group: 'portal', permission: 'viewPatientPortal' },
  { to: '/portal/scriptural', label: 'Scriptural Healing', icon: BookHeart, group: 'portal', permission: 'viewPatientPortal' },
  { to: '/portal/community', label: 'Community', icon: HeartHandshake, group: 'portal', permission: 'viewPatientPortal' },
  { to: '/portal/circles', label: 'Healing Circles', icon: Radio, group: 'portal', permission: 'viewPatientPortal' },
  { to: '/portal/messages', label: 'Messages', icon: MessagesSquare, group: 'portal', permission: 'viewPatientPortal', badgeKey: 'messages' },
  { to: '/portal/billing', label: 'Billing', icon: Receipt, group: 'portal', permission: 'viewPatientPortal' },
  { to: '/portal/privacy', label: 'Privacy & Access', icon: ShieldCheck, group: 'portal', permission: 'viewPatientPortal' },
  { to: '/portal/profile', label: 'My Profile', icon: UserRound, group: 'portal', permission: 'viewPatientPortal' },
  // Staff console.
  { to: '/dashboard', label: 'Dashboard', icon: LayoutDashboard, end: true, group: 'clinical', permission: 'viewStaffDashboard' },
  { to: '/worklist', label: 'Clinical Worklist', icon: ListChecks, group: 'clinical', permission: 'viewWorklist' },
  { to: '/nursing', label: 'Ward Board', icon: BedDouble, group: 'clinical', permission: 'viewNursing' },
  { to: '/patients', label: 'Patients', icon: Users, group: 'clinical', permission: 'viewPatients' },
  { to: '/appointments', label: 'Appointments', icon: CalendarClock, group: 'clinical', permission: 'viewAppointments' },
  { to: '/messages', label: 'Messages', icon: MessagesSquare, group: 'clinical', permission: 'viewMessages', badgeKey: 'messages' },
  { to: '/lab', label: 'Lab Queue', icon: FlaskConical, group: 'clinical', permission: 'viewLab' },
  { to: '/pharmacy', label: 'Pharmacy', icon: Pill, group: 'operations', permission: 'viewPharmacy' },
  { to: '/inventory', label: 'Inventory', icon: Package, group: 'operations', permission: 'viewInventory' },
  { to: '/billing', label: 'Billing', icon: Receipt, group: 'operations', permission: 'viewBilling' },
  { to: '/audit-logs', label: 'Audit Logs', icon: ShieldCheck, group: 'operations', permission: 'viewAuditLog' },
  { to: '/users', label: 'User Management', icon: UserCog, group: 'operations', permission: 'manageUsers' },
  { to: '/onboarding', label: 'Onboarding', icon: UserPlus, group: 'operations', permission: 'manageOnboarding' },
]

export const NAV_GROUPS = [
  { key: 'portal', label: 'My Health' },
  { key: 'clinical', label: 'Clinical' },
  { key: 'operations', label: 'Operations' },
]

/** Nav items visible to a given role, grouped for rendering. */
export function navItemsFor(role) {
  return NAV_ITEMS.filter((item) => !item.permission || can(role, item.permission))
}
