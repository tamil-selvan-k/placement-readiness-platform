import { useState } from 'react'
import { Link } from 'react-router-dom'
import { Building2, ChevronRight, Plus } from 'lucide-react'
import { PageContainer } from '../../components/layout/PageContainer'
import { PageHero } from '../../components/layout/PageHero'
import { EmptyState } from '../../components/ui/EmptyState'
import { Modal } from '../../components/ui/Modal'
import { Input } from '../../components/ui/Input'
import { Button } from '../../components/ui/Button'
import { useInstitutions, useCreateInstitution } from '../../hooks/useAdmin'
import { Skeleton, SkeletonHero, SkeletonBadge } from '../../components/ui/Skeleton'

function InstitutionsSkeleton() {
  return (
    <PageContainer className="bg-slate-50 min-h-screen">
      <SkeletonHero />
      <div className="space-y-3">
        {[1, 2, 3, 4].map((i) => (
          <div key={i} className="animate-pulse flex items-center gap-4 bg-white dark:bg-gray-800 rounded-2xl border border-blue-100 dark:border-gray-700 p-5">
            <Skeleton className="w-10 h-10 rounded-xl flex-shrink-0" />
            <div className="flex-1">
              <Skeleton className="h-4 w-48 mb-2" />
              <Skeleton className="h-3 w-32" />
            </div>
            <SkeletonBadge />
            <Skeleton className="w-5 h-5 rounded" />
          </div>
        ))}
      </div>
    </PageContainer>
  )
}

function statusChip(status: string): string {
  switch (status) {
    case 'ACTIVE':
      return 'bg-green-100 text-green-700'
    case 'SUSPENDED':
      return 'bg-orange-100 text-orange-700'
    case 'ARCHIVED':
      return 'bg-gray-100 text-gray-700'
    default:
      return 'bg-gray-100 text-gray-700'
  }
}

function formatDate(iso: string): string {
  return new Date(iso).toLocaleDateString(undefined, {
    year: 'numeric',
    month: 'short',
    day: 'numeric',
  })
}

export default function InstitutionsPage() {
  const { data: institutions, isLoading } = useInstitutions()
  const createInstitution = useCreateInstitution()

  const [createOpen, setCreateOpen] = useState(false)
  const [form, setForm] = useState({ name: '', slug: '', institution_type: '' })
  const [error, setError] = useState('')

  function handleSubmit(e: React.FormEvent) {
    e.preventDefault()
    setError('')
    if (!form.name.trim() || !form.slug.trim()) {
      setError('Name and slug are required.')
      return
    }
    createInstitution.mutate(
      {
        name: form.name.trim(),
        slug: form.slug.trim(),
        institution_type: form.institution_type.trim() || undefined,
      },
      {
        onSuccess: () => {
          setCreateOpen(false)
          setForm({ name: '', slug: '', institution_type: '' })
        },
        onError: () => setError('Failed to create institution.'),
      }
    )
  }

  if (isLoading) return <InstitutionsSkeleton />

  return (
    <PageContainer className="bg-slate-50 min-h-screen">
      <PageHero badge="Super Admin" title="Institutions" subtitle="Manage all institutions on the platform">
        <button
          type="button"
          className="inline-flex items-center gap-2 bg-white text-blue-700 font-semibold text-sm px-5 py-2.5 rounded-full shadow-sm hover:bg-blue-50 dark:hover:bg-blue-900/30 transition-colors"
          onClick={() => setCreateOpen(true)}
        >
          <Plus className="w-4 h-4" />
          New Institution
        </button>
      </PageHero>

      <div className="bg-white rounded-2xl shadow-sm border border-slate-100">
        {!isLoading && (!institutions?.length ? (
          <EmptyState
            icon={Building2}
            title="No institutions yet"
            description="Create the first institution to get started."
            action={{ label: 'New Institution', onClick: () => setCreateOpen(true) }}
          />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-slate-100">
                  <th className="text-left px-6 py-3 text-xs font-semibold text-slate-500 uppercase tracking-wider">
                    Name
                  </th>
                  <th className="text-left px-6 py-3 text-xs font-semibold text-slate-500 uppercase tracking-wider">
                    Slug
                  </th>
                  <th className="text-left px-6 py-3 text-xs font-semibold text-slate-500 uppercase tracking-wider">
                    Type
                  </th>
                  <th className="text-left px-6 py-3 text-xs font-semibold text-slate-500 uppercase tracking-wider">
                    Status
                  </th>
                  <th className="text-left px-6 py-3 text-xs font-semibold text-slate-500 uppercase tracking-wider">
                    Created
                  </th>
                  <th className="px-6 py-3" />
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-50">
                {institutions.map((inst) => (
                  <tr key={inst.id} className="hover:bg-slate-50 dark:hover:bg-gray-700/40 transition-colors">
                    <td className="px-6 py-4 font-medium text-slate-900 dark:text-gray-100">{inst.name}</td>
                    <td className="px-6 py-4 text-slate-600 font-mono text-xs">{inst.slug}</td>
                    <td className="px-6 py-4 text-slate-600">{inst.institution_type ?? '—'}</td>
                    <td className="px-6 py-4">
                      <span
                        className={`text-xs font-semibold px-3 py-1 rounded-full ${statusChip(inst.institution_status)}`}
                      >
                        {inst.institution_status}
                      </span>
                    </td>
                    <td className="px-6 py-4 text-slate-500">{formatDate(inst.created_at)}</td>
                    <td className="px-6 py-4 text-right">
                      <Link to={`/admin/institutions/${inst.id}`}>
                        <ChevronRight className="w-4 h-4 text-slate-400 inline" />
                      </Link>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ))}
      </div>

      <Modal
        isOpen={createOpen}
        onClose={() => {
          setCreateOpen(false)
          setError('')
          setForm({ name: '', slug: '', institution_type: '' })
        }}
        title="New Institution"
      >
        <form onSubmit={handleSubmit} className="space-y-4">
          <Input
            label="Name"
            value={form.name}
            onChange={(e) => setForm((f) => ({ ...f, name: e.target.value }))}
            placeholder="Acme University"
            required
          />
          <Input
            label="Slug"
            value={form.slug}
            onChange={(e) => setForm((f) => ({ ...f, slug: e.target.value }))}
            placeholder="acme-university"
            required
          />
          <Input
            label="Type (optional)"
            value={form.institution_type}
            onChange={(e) => setForm((f) => ({ ...f, institution_type: e.target.value }))}
            placeholder="UNIVERSITY"
          />
          {error && <p className="text-sm text-red-600">{error}</p>}
          <div className="flex justify-end gap-3 pt-2">
            <Button
              type="button"
              variant="ghost"
              onClick={() => {
                setCreateOpen(false)
                setError('')
                setForm({ name: '', slug: '', institution_type: '' })
              }}
            >
              Cancel
            </Button>
            <Button type="submit" disabled={createInstitution.isPending}>
              {createInstitution.isPending ? 'Creating…' : 'Create'}
            </Button>
          </div>
        </form>
      </Modal>
    </PageContainer>
  )
}
