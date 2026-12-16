import { useCallback, useEffect, useState } from 'react'
import { AlertTriangle, Package, Pencil, Plus, Search, Trash2, X } from 'lucide-react'
import api, { getErrorMessage } from '../api/client'
import Modal from '../components/Modal'
import ConfirmDialog from '../components/ConfirmDialog'
import { useAuth } from '../context/AuthContext'
import { can } from '../lib/roles'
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

const EMPTY_FORM = {
  name: '',
  sku: '',
  category: 'Medication',
  quantity_in_stock: '0',
  reorder_level: '0',
  unit_price: '',
}

/** Create / edit modal for a stock item. */
function ItemFormModal({ open, item, onClose, onSaved }) {
  const isEdit = Boolean(item)
  const [form, setForm] = useState(EMPTY_FORM)
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    if (!open) return
    setError('')
    setForm(
      item
        ? {
            name: item.name,
            sku: item.sku,
            category: item.category ?? '',
            quantity_in_stock: String(item.quantity_in_stock ?? 0),
            reorder_level: String(item.reorder_level ?? 0),
            unit_price: item.unit_price != null ? String(item.unit_price) : '',
          }
        : EMPTY_FORM,
    )
  }, [open, item])

  function set(field, value) {
    setForm((prev) => ({ ...prev, [field]: value }))
  }

  async function handleSubmit(event) {
    event.preventDefault()
    setSubmitting(true)
    setError('')
    const payload = {
      name: form.name.trim(),
      sku: form.sku.trim(),
      category: form.category.trim() || null,
      quantity_in_stock: Number(form.quantity_in_stock) || 0,
      reorder_level: Number(form.reorder_level) || 0,
      unit_price: form.unit_price === '' ? null : Number(form.unit_price),
    }
    try {
      const { data } = isEdit
        ? await api.put(`/inventory/${item.id}`, payload)
        : await api.post('/inventory/', payload)
      onSaved(data, isEdit)
      onClose()
    } catch (err) {
      setError(getErrorMessage(err))
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <Modal
      open={open}
      onClose={onClose}
      title={isEdit ? 'Edit stock item' : 'Add stock item'}
      subtitle="Store & inventory catalogue"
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
            form="inventory-form"
            disabled={submitting || !form.name.trim() || !form.sku.trim()}
            className="inline-flex items-center gap-2 rounded-lg bg-brand-600 px-4 py-2 text-sm font-semibold text-white shadow-sm transition hover:bg-brand-700 disabled:opacity-60"
          >
            {submitting ? <Spinner className="h-4 w-4" /> : null}
            {isEdit ? 'Save changes' : 'Add item'}
          </button>
        </>
      }
    >
      <form id="inventory-form" onSubmit={handleSubmit} className="space-y-4">
        {error ? <Alert tone="red">{error}</Alert> : null}

        <FormField label="Name" htmlFor="inv-name" required>
          <input
            id="inv-name"
            value={form.name}
            onChange={(event) => set('name', event.target.value)}
            className={inputClass}
            placeholder="e.g. Amoxicillin 500mg Cap"
            required
          />
        </FormField>

        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <FormField label="SKU" htmlFor="inv-sku" required>
            <input
              id="inv-sku"
              value={form.sku}
              onChange={(event) => set('sku', event.target.value)}
              className={inputClass}
              placeholder="MED-AMOX-500"
              required
            />
          </FormField>
          <FormField label="Category" htmlFor="inv-category">
            <select
              id="inv-category"
              value={form.category}
              onChange={(event) => set('category', event.target.value)}
              className={inputClass}
            >
              <option value="Medication">Medication</option>
              <option value="Supplies">Supplies</option>
              <option value="Equipment">Equipment</option>
              <option value="">Other</option>
            </select>
          </FormField>
        </div>

        <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
          <FormField label="In stock" htmlFor="inv-qty">
            <input
              id="inv-qty"
              type="number"
              min="0"
              value={form.quantity_in_stock}
              onChange={(event) => set('quantity_in_stock', event.target.value)}
              className={inputClass}
            />
          </FormField>
          <FormField label="Reorder level" htmlFor="inv-reorder">
            <input
              id="inv-reorder"
              type="number"
              min="0"
              value={form.reorder_level}
              onChange={(event) => set('reorder_level', event.target.value)}
              className={inputClass}
            />
          </FormField>
          <FormField label="Unit price" htmlFor="inv-price" hint="Optional">
            <input
              id="inv-price"
              type="number"
              min="0"
              step="0.01"
              value={form.unit_price}
              onChange={(event) => set('unit_price', event.target.value)}
              className={inputClass}
              placeholder="0.00"
            />
          </FormField>
        </div>
      </form>
    </Modal>
  )
}

export default function InventoryStore() {
  const { user } = useAuth()
  const canManage = can(user?.role, 'manageInventory')

  const [items, setItems] = useState([])
  const [query, setQuery] = useState('')
  const [lowStockOnly, setLowStockOnly] = useState(false)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [banner, setBanner] = useState('')
  const [formItem, setFormItem] = useState(null) // null | {} (new) | item
  const [formOpen, setFormOpen] = useState(false)
  const [deleteTarget, setDeleteTarget] = useState(null)
  const [deleting, setDeleting] = useState(false)

  const load = useCallback(async () => {
    setLoading(true)
    try {
      const params = { limit: 300 }
      if (query.trim()) params.q = query.trim()
      if (lowStockOnly) params.low_stock = true
      const { data } = await api.get('/inventory/', { params })
      setItems(data)
      setError('')
    } catch (err) {
      setError(getErrorMessage(err))
    } finally {
      setLoading(false)
    }
  }, [query, lowStockOnly])

  useEffect(() => {
    const timer = setTimeout(load, 250)
    return () => clearTimeout(timer)
  }, [load])

  function openNew() {
    setFormItem(null)
    setFormOpen(true)
  }

  function openEdit(item) {
    setFormItem(item)
    setFormOpen(true)
  }

  function handleSaved(_saved, isEdit) {
    setBanner(isEdit ? 'Stock item updated.' : 'Stock item added.')
    load()
  }

  async function handleDelete() {
    setDeleting(true)
    try {
      await api.delete(`/inventory/${deleteTarget.id}`)
      setBanner(`Removed ${deleteTarget.name}.`)
      setDeleteTarget(null)
      load()
    } catch (err) {
      setError(getErrorMessage(err))
    } finally {
      setDeleting(false)
    }
  }

  const lowCount = items.filter((item) => item.is_low_stock).length

  return (
    <div className="animate-fade-in space-y-5">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-xl font-semibold tracking-tight text-slate-900">Inventory</h1>
          <p className="mt-1 text-sm text-slate-500">
            Store catalogue with live stock levels and reorder alerts.
          </p>
        </div>
        {canManage ? (
          <button
            type="button"
            onClick={openNew}
            className="inline-flex items-center gap-2 rounded-lg bg-brand-600 px-4 py-2 text-sm font-semibold text-white shadow-sm transition hover:bg-brand-700"
          >
            <Plus className="h-4 w-4" />
            Add item
          </button>
        ) : null}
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
        <div className="flex flex-wrap items-center gap-3 border-b border-slate-100 px-4 py-3">
          <div className="relative min-w-0 flex-1">
            <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
            <input
              type="search"
              value={query}
              onChange={(event) => setQuery(event.target.value)}
              placeholder="Search by name, SKU or category…"
              className="w-full rounded-lg border border-slate-300 bg-white py-2 pl-9 pr-9 text-sm text-slate-800 placeholder:text-slate-400 shadow-sm transition focus:border-brand-500 focus:outline-none focus:ring-2 focus:ring-brand-500/20"
            />
            {query ? (
              <button
                type="button"
                onClick={() => setQuery('')}
                className="absolute right-2.5 top-1/2 -translate-y-1/2 rounded p-0.5 text-slate-400 hover:text-slate-600"
                aria-label="Clear search"
              >
                <X className="h-4 w-4" />
              </button>
            ) : null}
          </div>
          <label className="inline-flex cursor-pointer items-center gap-2 rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs font-medium text-slate-600">
            <input
              type="checkbox"
              checked={lowStockOnly}
              onChange={(event) => setLowStockOnly(event.target.checked)}
              className="h-4 w-4 rounded border-slate-300 text-brand-600 focus:ring-brand-500/30"
            />
            Low stock only
          </label>
          <div className="flex items-center gap-2 text-xs text-slate-500">
            {loading ? <Spinner className="h-3.5 w-3.5 text-brand-600" /> : null}
            <span>
              {loading
                ? 'Loading…'
                : `${items.length} item${items.length === 1 ? '' : 's'}${
                    lowCount ? ` · ${lowCount} low` : ''
                  }`}
            </span>
          </div>
        </div>

        {loading ? (
          <FullPageLoader label="Loading inventory…" />
        ) : items.length === 0 ? (
          <EmptyState
            icon={Package}
            title="No items found"
            description={
              query || lowStockOnly
                ? 'Try adjusting your search or filters.'
                : 'Add your first stock item to get started.'
            }
          />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[860px] border-collapse text-left">
              <thead>
                <tr className="border-b border-slate-100 text-[11px] uppercase tracking-wide text-slate-400">
                  <th className="px-5 py-3 font-semibold">Item</th>
                  <th className="px-5 py-3 font-semibold">SKU</th>
                  <th className="px-5 py-3 font-semibold">Category</th>
                  <th className="px-5 py-3 font-semibold">In stock</th>
                  <th className="px-5 py-3 font-semibold">Reorder at</th>
                  <th className="px-5 py-3 font-semibold">Unit price</th>
                  <th className="px-5 py-3 font-semibold">Status</th>
                  {canManage ? <th className="px-5 py-3" /> : null}
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-50">
                {items.map((item) => (
                  <tr key={item.id} className="transition hover:bg-slate-50">
                    <td className="px-5 py-3 text-sm font-medium text-slate-800">{item.name}</td>
                    <td className="px-5 py-3 font-mono text-xs text-slate-500">{item.sku}</td>
                    <td className="px-5 py-3 text-sm text-slate-600">{item.category || '—'}</td>
                    <td className="px-5 py-3 text-sm font-semibold text-slate-800">
                      {item.quantity_in_stock}
                    </td>
                    <td className="px-5 py-3 text-sm text-slate-600">{item.reorder_level}</td>
                    <td className="px-5 py-3 text-sm text-slate-600">
                      {item.unit_price != null ? `$${Number(item.unit_price).toFixed(2)}` : '—'}
                    </td>
                    <td className="px-5 py-3">
                      {item.is_low_stock ? (
                        <Badge tone="red">
                          <AlertTriangle className="h-3 w-3" />
                          Low stock
                        </Badge>
                      ) : (
                        <Badge tone="green">In stock</Badge>
                      )}
                    </td>
                    {canManage ? (
                      <td className="px-5 py-3">
                        <div className="flex items-center justify-end gap-1">
                          <button
                            type="button"
                            onClick={() => openEdit(item)}
                            className="rounded-lg p-2 text-slate-400 transition hover:bg-slate-100 hover:text-slate-700"
                            aria-label={`Edit ${item.name}`}
                          >
                            <Pencil className="h-4 w-4" />
                          </button>
                          <button
                            type="button"
                            onClick={() => setDeleteTarget(item)}
                            className="rounded-lg p-2 text-slate-400 transition hover:bg-rose-50 hover:text-rose-600"
                            aria-label={`Delete ${item.name}`}
                          >
                            <Trash2 className="h-4 w-4" />
                          </button>
                        </div>
                      </td>
                    ) : null}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      <ItemFormModal
        open={formOpen}
        item={formItem}
        onClose={() => setFormOpen(false)}
        onSaved={handleSaved}
      />

      <ConfirmDialog
        open={Boolean(deleteTarget)}
        busy={deleting}
        title="Delete stock item"
        message={`Remove “${deleteTarget?.name}” from the inventory? This cannot be undone.`}
        confirmLabel="Delete"
        onClose={() => setDeleteTarget(null)}
        onConfirm={handleDelete}
      />
    </div>
  )
}
