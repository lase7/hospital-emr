import { useCallback, useEffect, useState } from 'react'
import { Pencil, Trash2, UserCog, UserPlus, X } from 'lucide-react'
import api, { getErrorMessage } from '../api/client'
import Modal from '../components/Modal'
import ConfirmDialog from '../components/ConfirmDialog'
import { useAuth } from '../context/AuthContext'
import { ROLE_TONES, roleLabel } from '../lib/roles'
import {
  Alert,
  Badge,
  Card,
  EmptyState,
  FormField,
  FullPageLoader,
  Spinner,
  inputClass,
} from '../components/ui'

const FALLBACK_ROLES = [
  'super_admin',
  'admin',
  'doctor',
  'nurse',
  'pharmacist',
  'lab_tech',
  'storekeeper',
  'patient',
]

/** Create / edit modal for a user account. */
function UserFormModal({ open, user, roles, onClose, onSaved }) {
  const isEdit = Boolean(user)
  const [form, setForm] = useState({
    full_name: '',
    email: '',
    role: 'doctor',
    password: '',
    is_active: true,
  })
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    if (!open) return
    setError('')
    setForm(
      user
        ? {
            full_name: user.full_name,
            email: user.email,
            role: user.role,
            password: '',
            is_active: user.is_active,
          }
        : { full_name: '', email: '', role: 'doctor', password: '', is_active: true },
    )
  }, [open, user])

  function set(field, value) {
    setForm((prev) => ({ ...prev, [field]: value }))
  }

  async function handleSubmit(event) {
    event.preventDefault()
    setSubmitting(true)
    setError('')
    try {
      let data
      if (isEdit) {
        const payload = {
          full_name: form.full_name.trim(),
          email: form.email.trim(),
          role: form.role,
          is_active: form.is_active,
        }
        if (form.password) payload.password = form.password
        ;({ data } = await api.put(`/users/${user.id}`, payload))
      } else {
        ;({ data } = await api.post('/users/', {
          full_name: form.full_name.trim(),
          email: form.email.trim(),
          role: form.role,
          password: form.password,
        }))
      }
      onSaved(data, isEdit)
      onClose()
    } catch (err) {
      setError(getErrorMessage(err))
    } finally {
      setSubmitting(false)
    }
  }

  const passwordOk = form.password.length === 0 || form.password.length >= 6

  return (
    <Modal
      open={open}
      onClose={onClose}
      title={isEdit ? 'Edit user' : 'Create user'}
      subtitle="Accounts & access control"
      footer={
        <>
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-700 transition hover:bg-slate-50"
          >
            Cancel
          </button>
          <button
            type="submit"
            form="user-form"
            disabled={
              submitting ||
              !form.full_name.trim() ||
              !form.email.trim() ||
              (!isEdit && form.password.length < 6) ||
              !passwordOk
            }
            className="inline-flex items-center gap-2 rounded-lg bg-brand-600 px-4 py-2 text-sm font-semibold text-white shadow-sm transition hover:bg-brand-700 disabled:opacity-60"
          >
            {submitting ? <Spinner className="h-4 w-4" /> : null}
            {isEdit ? 'Save changes' : 'Create user'}
          </button>
        </>
      }
    >
      <form id="user-form" onSubmit={handleSubmit} className="space-y-4">
        {error ? <Alert tone="red">{error}</Alert> : null}

        <FormField label="Full name" htmlFor="user-name" required>
          <input
            id="user-name"
            value={form.full_name}
            onChange={(event) => set('full_name', event.target.value)}
            className={inputClass}
            placeholder="Jane Doe"
            required
          />
        </FormField>

        <FormField label="Email" htmlFor="user-email" required>
          <input
            id="user-email"
            type="email"
            value={form.email}
            onChange={(event) => set('email', event.target.value)}
            className={inputClass}
            placeholder="jane.doe@hospital.local"
            required
          />
        </FormField>

        <FormField label="Role" htmlFor="user-role" required>
          <select
            id="user-role"
            value={form.role}
            onChange={(event) => set('role', event.target.value)}
            className={inputClass}
          >
            {roles.map((role) => (
              <option key={role} value={role}>
                {roleLabel(role)}
              </option>
            ))}
          </select>
        </FormField>

        <FormField
          label={isEdit ? 'New password' : 'Password'}
          htmlFor="user-password"
          required={!isEdit}
          hint={isEdit ? 'Leave blank to keep the current password.' : 'At least 6 characters.'}
          error={!passwordOk ? 'Password must be at least 6 characters.' : undefined}
        >
          <input
            id="user-password"
            type="password"
            value={form.password}
            onChange={(event) => set('password', event.target.value)}
            className={inputClass}
            placeholder="••••••••"
            required={!isEdit}
          />
        </FormField>

        {isEdit ? (
          <label className="flex items-center gap-2.5 rounded-lg border border-slate-200 px-3 py-2.5">
            <input
              type="checkbox"
              checked={form.is_active}
              onChange={(event) => set('is_active', event.target.checked)}
              className="h-4 w-4 rounded border-slate-300 text-brand-600 focus:ring-brand-500/30"
            />
            <span className="text-sm text-slate-700">
              Account active (can sign in)
            </span>
          </label>
        ) : null}
      </form>
    </Modal>
  )
}

export default function AdminUsers() {
  const { user: currentUser } = useAuth()

  const [users, setUsers] = useState([])
  const [roles, setRoles] = useState(FALLBACK_ROLES)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [banner, setBanner] = useState('')
  const [formOpen, setFormOpen] = useState(false)
  const [formUser, setFormUser] = useState(null)
  const [deleteTarget, setDeleteTarget] = useState(null)
  const [deleting, setDeleting] = useState(false)

  const load = useCallback(async () => {
    setLoading(true)
    try {
      const [usersRes, rolesRes] = await Promise.all([
        api.get('/users/'),
        api.get('/users/roles'),
      ])
      setUsers(usersRes.data)
      if (Array.isArray(rolesRes.data?.roles) && rolesRes.data.roles.length) {
        setRoles(rolesRes.data.roles)
      }
      setError('')
    } catch (err) {
      setError(getErrorMessage(err))
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    load()
  }, [load])

  function handleSaved(saved, isEdit) {
    setBanner(isEdit ? `Updated ${saved.full_name}.` : `Created ${saved.full_name}.`)
    load()
  }

  async function handleDelete() {
    setDeleting(true)
    try {
      await api.delete(`/users/${deleteTarget.id}`)
      setBanner(`Deleted ${deleteTarget.full_name}.`)
      setDeleteTarget(null)
      load()
    } catch (err) {
      setError(getErrorMessage(err))
    } finally {
      setDeleting(false)
    }
  }

  return (
    <div className="animate-fade-in space-y-5">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-xl font-semibold tracking-tight text-slate-900">
            User Management
          </h1>
          <p className="mt-1 text-sm text-slate-500">
            Create staff accounts and manage roles &amp; access.
          </p>
        </div>
        <button
          type="button"
          onClick={() => {
            setFormUser(null)
            setFormOpen(true)
          }}
          className="inline-flex items-center gap-2 rounded-lg bg-brand-600 px-4 py-2 text-sm font-semibold text-white shadow-sm transition hover:bg-brand-700"
        >
          <UserPlus className="h-4 w-4" />
          Create user
        </button>
      </div>

      {banner ? (
        <Alert tone="green">
          <div className="flex items-center justify-between gap-3">
            <span>{banner}</span>
            <button
              type="button"
              onClick={() => setBanner('')}
              className="text-emerald-600 hover:text-emerald-800"
              aria-label="Dismiss"
            >
              <X className="h-4 w-4" />
            </button>
          </div>
        </Alert>
      ) : null}

      {error ? <Alert tone="red">{error}</Alert> : null}

      <Card>
        {loading ? (
          <FullPageLoader label="Loading users…" />
        ) : users.length === 0 ? (
          <EmptyState icon={UserCog} title="No users" description="Create the first account." />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[720px] border-collapse text-left">
              <thead>
                <tr className="border-b border-slate-100 text-[11px] uppercase tracking-wide text-slate-400">
                  <th className="px-5 py-3 font-semibold">User</th>
                  <th className="px-5 py-3 font-semibold">Email</th>
                  <th className="px-5 py-3 font-semibold">Role</th>
                  <th className="px-5 py-3 font-semibold">Status</th>
                  <th className="px-5 py-3" />
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-50">
                {users.map((account) => {
                  const isSelf = account.id === currentUser?.id
                  return (
                    <tr key={account.id} className="transition hover:bg-slate-50">
                      <td className="px-5 py-3">
                        <span className="text-sm font-medium text-slate-800">
                          {account.full_name}
                        </span>
                        {isSelf ? (
                          <span className="ml-2 text-[11px] font-medium text-brand-600">
                            You
                          </span>
                        ) : null}
                      </td>
                      <td className="px-5 py-3 text-sm text-slate-600">{account.email}</td>
                      <td className="px-5 py-3">
                        <Badge tone={ROLE_TONES[account.role] ?? 'neutral'}>
                          {roleLabel(account.role)}
                        </Badge>
                      </td>
                      <td className="px-5 py-3">
                        {account.is_active ? (
                          <Badge tone="green">Active</Badge>
                        ) : (
                          <Badge tone="neutral">Disabled</Badge>
                        )}
                      </td>
                      <td className="px-5 py-3">
                        <div className="flex items-center justify-end gap-1">
                          <button
                            type="button"
                            onClick={() => {
                              setFormUser(account)
                              setFormOpen(true)
                            }}
                            className="rounded-lg p-2 text-slate-400 transition hover:bg-slate-100 hover:text-slate-700"
                            aria-label={`Edit ${account.full_name}`}
                          >
                            <Pencil className="h-4 w-4" />
                          </button>
                          <button
                            type="button"
                            onClick={() => setDeleteTarget(account)}
                            disabled={isSelf}
                            title={isSelf ? 'You cannot delete your own account' : undefined}
                            className="rounded-lg p-2 text-slate-400 transition hover:bg-rose-50 hover:text-rose-600 disabled:cursor-not-allowed disabled:opacity-40 disabled:hover:bg-transparent disabled:hover:text-slate-400"
                            aria-label={`Delete ${account.full_name}`}
                          >
                            <Trash2 className="h-4 w-4" />
                          </button>
                        </div>
                      </td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      <UserFormModal
        open={formOpen}
        user={formUser}
        roles={roles}
        onClose={() => setFormOpen(false)}
        onSaved={handleSaved}
      />

      <ConfirmDialog
        open={Boolean(deleteTarget)}
        busy={deleting}
        title="Delete user"
        message={`Delete ${deleteTarget?.full_name}? They will immediately lose access.`}
        confirmLabel="Delete"
        onClose={() => setDeleteTarget(null)}
        onConfirm={handleDelete}
      />
    </div>
  )
}
